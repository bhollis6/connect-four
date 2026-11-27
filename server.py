#!/usr/bin/env python3
"""
Connect Four Network Game Server (CS 457 Sprint 3-5)

Author: Braden Hollis
Course: CS 457 - Computer Networks
Environment: Python 3.x (Compatible with CML Alpine Linux nodes and local developer machines)

Architectural Overview:
- Transport Layer: TCP stream sockets (AF_INET, SOCK_STREAM)
- Framing: Newline-delimited ('\\n') JSON payloads (UTF-8 encoded)
- Concurrency Model: Non-blocking I/O multiplexing using the `selectors` module
- Write Resilience: Per-session write buffers with EVENT_WRITE handling for impaired links
- Stateful Reconnection: Preserves game state (board, scores, turn) across abrupt drops for
  a configurable grace period (default 60s), allowing clients to resume via STATE_RESUME
- FSM Lifecycle: INIT -> WAITING_FOR_PLAYERS -> GAME_START -> PLAYER_TURN <-> EVALUATE_MOVE
                 -> WAITING_FOR_RECONNECT -> GAME_OVER -> CLEANUP
- Network Address: Binds to 0.0.0.0 on a user-specified port (1024-65535)
"""

import argparse
import functools
import json
import selectors
import socket
import sys
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Union

# Ensure all prints are unbuffered for real-time daemon logging
print = functools.partial(print, flush=True)

BOARD_ROWS = 6
BOARD_COLS = 7
DEFAULT_RECONNECT_GRACE_SECONDS = 60.0


class CustomArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints full help usage on missing/malformed arguments."""

    def error(self, message: str) -> None:
        sys.stderr.write(f"\n[ERROR] {message}\n\n")
        self.print_help(sys.stderr)
        sys.exit(2)


def validate_port(port_str: str) -> int:
    """Validates that the specified port is an integer within the unprivileged range (1024-65535)."""
    try:
        port_val = int(port_str)
    except ValueError:
        raise argparse.ArgumentTypeError(f"Invalid port '{port_str}'. Port must be an integer.")
    if not (1024 <= port_val <= 65535):
        raise argparse.ArgumentTypeError(
            f"Port {port_val} out of range. Port must be between 1024 and 65535."
        )
    return port_val


def validate_grace_period(grace_str: str) -> float:
    """Validates that the reconnection grace period is a positive number of seconds."""
    try:
        grace_val = float(grace_str)
    except ValueError:
        raise argparse.ArgumentTypeError(f"Invalid grace period '{grace_str}'. Must be a number.")
    if grace_val <= 0:
        raise argparse.ArgumentTypeError("Grace period must be greater than 0 seconds.")
    return grace_val


@dataclass
class PendingSession:
    """Represents a newly accepted TCP connection awaiting its CONNECT handshake."""

    sock: socket.socket
    addr: Tuple[str, int]
    buffer: bytearray = field(default_factory=bytearray)


@dataclass
class ClientSession:
    """Represents a registered player session (active or temporarily disconnected)."""

    sock: Optional[socket.socket]
    addr: Tuple[str, int]
    player_id: int
    alias: str
    status: str = "CONNECTED"  # "CONNECTED" or "TEMPORARILY_DISCONNECTED"
    disconnected_at: Optional[float] = None
    buffer: bytearray = field(default_factory=bytearray)
    write_buffer: bytearray = field(default_factory=bytearray)


def send_immediate_error(sock: socket.socket, error_message: str) -> None:
    """Best-effort send of a single ERROR frame to an unaccepted/rejected socket."""
    try:
        payload = (json.dumps({"message_type": "ERROR", "error_message": error_message}) + "\n").encode(
            "utf-8"
        )
        sock.settimeout(0.5)
        sock.sendall(payload)
    except OSError:
        pass


def extract_messages_from_buffer(buffer: bytearray) -> List[dict]:
    """
    Scans a bytearray stream buffer for newline delimiters ('\\n').
    Extracts all fully-received JSON messages and trims them from the buffer.
    Incomplete frames remain in the buffer for future recv() chunks.
    """
    messages = []
    while True:
        pos = buffer.find(b"\n")
        if pos == -1:
            break
        frame_bytes = buffer[:pos]
        del buffer[: pos + 1]
        line = frame_bytes.decode("utf-8", errors="replace").strip()
        if line:
            try:
                parsed = json.loads(line)
                messages.append(parsed)
            except json.JSONDecodeError as err:
                print(f"[SERVER WARNING] Malformed JSON received: {line} ({err})")
    return messages


def check_winner(board: List[List[int]]) -> int:
    """
    Evaluates the 6x7 grid for Connect Four victory conditions:
    horizontal, vertical, diagonal down-right, and diagonal up-right.
    Returns:
        1 if Player 1 won,
        2 if Player 2 won,
        0 if no winner detected yet.
    """
    # 1. Horizontal check
    for r in range(BOARD_ROWS):
        for c in range(BOARD_COLS - 3):
            val = board[r][c]
            if val != 0 and val == board[r][c + 1] == board[r][c + 2] == board[r][c + 3]:
                return val

    # 2. Vertical check
    for r in range(BOARD_ROWS - 3):
        for c in range(BOARD_COLS):
            val = board[r][c]
            if val != 0 and val == board[r + 1][c] == board[r + 2][c] == board[r + 3][c]:
                return val

    # 3. Diagonal down-right check (\)
    for r in range(BOARD_ROWS - 3):
        for c in range(BOARD_COLS - 3):
            val = board[r][c]
            if (
                val != 0
                and val == board[r + 1][c + 1] == board[r + 2][c + 2] == board[r + 3][c + 3]
            ):
                return val

    # 4. Diagonal up-right check (/)
    for r in range(3, BOARD_ROWS):
        for c in range(BOARD_COLS - 3):
            val = board[r][c]
            if (
                val != 0
                and val == board[r - 1][c + 1] == board[r - 2][c + 2] == board[r - 3][c + 3]
            ):
                return val

    return 0


def is_board_full(board: List[List[int]]) -> bool:
    """Returns True if all columns are filled at row 0 (top row), indicating a draw."""
    return all(board[0][c] != 0 for c in range(BOARD_COLS))


def drop_piece(board: List[List[int]], col_idx: int, player_num: int) -> int:
    """
    Drops a player's piece into the specified column (0-indexed).
    Gravity simulates dropping to the lowest empty row.
    Returns the row index where piece landed, or -1 if column is full.
    """
    for r in range(BOARD_ROWS - 1, -1, -1):
        if board[r][col_idx] == 0:
            board[r][col_idx] = player_num
            return r
    return -1


class ConnectFourServer:
    """
    Non-blocking multiplexed Connect Four Game Server utilizing `selectors`.
    Enforces authoritative state management, turn alternation, scoreboard tracking,
    and stateful disconnect/reconnect recovery across impaired links.
    """

    def __init__(
        self,
        host: str,
        port: int,
        grace_period: float = DEFAULT_RECONNECT_GRACE_SECONDS,
    ) -> None:
        self.host = host
        self.port = port
        self.grace_period = grace_period
        self.selector = selectors.DefaultSelector()
        self.server_sock: Optional[socket.socket] = None
        self.pending_sessions: Dict[socket.socket, PendingSession] = {}
        self.client_sessions: Dict[int, ClientSession] = {}
        self.board: List[List[int]] = [[0] * BOARD_COLS for _ in range(BOARD_ROWS)]
        self.fsm_state = "INIT"
        self.paused_from_state: Optional[str] = None
        self.active_player = 1
        self.starting_player = 1
        self.running = False

        # Persistent session scoreboard across multiple rounds
        self.match_scores = {
            "player_1_wins": 0,
            "player_2_wins": 0,
            "draws": 0,
            "rounds_played": 0,
        }

    def start(self) -> None:
        """Initializes the TCP server socket, binds to 0.0.0.0, and enters the selector loop."""
        self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_sock.bind((self.host, self.port))
        self.server_sock.listen(5)
        self.server_sock.setblocking(False)

        # Register server listening socket with selector for read events (incoming connections)
        self.selector.register(self.server_sock, selectors.EVENT_READ, data=None)
        self.fsm_state = "WAITING_FOR_PLAYERS"
        self.running = True

        print("=" * 60)
        print(" Connect Four Authoritative Game Server")
        print(f" Listening on: {self.host}:{self.port} (All network interfaces)")
        print(" Concurrency Model: Non-Blocking I/O Multiplexing (`selectors`)")
        print(f" Reconnect Grace Period: {self.grace_period:g}s")
        print(f" Initial State: {self.fsm_state}")
        print("=" * 60)

        try:
            while self.running:
                events = self.selector.select(timeout=0.5)
                for key, mask in events:
                    if key.data is None:
                        self._accept_connection(key.fileobj)
                    elif isinstance(key.data, PendingSession):
                        self._service_pending(key, mask)
                    else:
                        self._service_client(key, mask)
                self._check_reconnect_timeouts()
        except KeyboardInterrupt:
            print("\n[SERVER] Server shutting down by admin request (Ctrl+C)...")
        finally:
            self._cleanup_all()

    def _accept_connection(self, listener_sock: socket.socket) -> None:
        """Accepts an incoming TCP connection into pending state until CONNECT identifies it."""
        try:
            client_sock, addr = listener_sock.accept()
        except BlockingIOError:
            return

        client_sock.setblocking(False)
        pending = PendingSession(sock=client_sock, addr=addr)
        self.pending_sessions[client_sock] = pending
        self.selector.register(client_sock, selectors.EVENT_READ, data=pending)
        print(f"[SERVER] Incoming TCP connection from {addr}. Awaiting CONNECT handshake.")

    def _close_pending(self, pending: PendingSession) -> None:
        """Unregisters and closes a pending socket."""
        self.pending_sessions.pop(pending.sock, None)
        try:
            self.selector.unregister(pending.sock)
        except (KeyError, ValueError):
            pass
        try:
            pending.sock.close()
        except OSError:
            pass

    def _service_pending(self, key: selectors.SelectorKey, mask: int) -> None:
        """Reads initial handshake frames from an unregistered pending connection."""
        pending: PendingSession = key.data
        sock = pending.sock

        if mask & selectors.EVENT_READ:
            try:
                chunk = sock.recv(1024)
            except BlockingIOError:
                return
            except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, OSError) as e:
                print(f"[SERVER] Pending connection {pending.addr} dropped before CONNECT: {e}")
                self._close_pending(pending)
                return

            if not chunk:
                self._close_pending(pending)
                return

            pending.buffer.extend(chunk)
            messages = extract_messages_from_buffer(pending.buffer)
            for msg in messages:
                if msg.get("message_type") == "CONNECT":
                    self._promote_or_reattach_pending(pending, msg)
                    return
                else:
                    send_immediate_error(sock, "Expected CONNECT handshake before other messages.")
                    self._close_pending(pending)
                    return

    def _promote_or_reattach_pending(self, pending: PendingSession, msg: dict) -> None:
        """
        Matches a pending CONNECT handshake to either:
        1. A TEMPORARILY_DISCONNECTED player session (stateful reconnection), OR
        2. An open lobby slot for a new game.
        """
        requested_alias = msg.get("player_id")
        if isinstance(requested_alias, str):
            requested_alias = requested_alias.strip()
        else:
            requested_alias = ""

        # 1. Check if this matches a TEMPORARILY_DISCONNECTED player in an active game
        if requested_alias:
            for pid, sess in self.client_sessions.items():
                if sess.status == "TEMPORARILY_DISCONNECTED" and sess.alias == requested_alias:
                    self.pending_sessions.pop(pending.sock, None)
                    sess.sock = pending.sock
                    sess.addr = pending.addr
                    sess.buffer = pending.buffer
                    sess.write_buffer.clear()
                    sess.status = "CONNECTED"
                    sess.disconnected_at = None
                    self.selector.modify(sess.sock, selectors.EVENT_READ, data=sess)

                    print(
                        f"[SERVER] Returning player '{sess.alias}' (Player {pid}) reconnected from {sess.addr}!"
                    )
                    self._handle_reconnection(sess)
                    return

        # 2. Check if room is already full (2 slots allocated, active or held)
        if len(self.client_sessions) >= 2 or self.fsm_state != "WAITING_FOR_PLAYERS":
            print(
                f"[SERVER] Rejecting connection from {pending.addr} (alias='{requested_alias}'): "
                "Game room full or alias does not match a disconnected player."
            )
            send_immediate_error(
                pending.sock,
                "Game room full. If reconnecting, verify you are using your exact original player alias.",
            )
            self._close_pending(pending)
            return

        # 3. Assign lowest available player slot (1 or 2)
        assigned_id = 1 if 1 not in self.client_sessions else 2
        alias = requested_alias if requested_alias else f"Player_{assigned_id}"

        # Prevent duplicate aliases between Player 1 and Player 2
        for existing in self.client_sessions.values():
            if existing.alias == alias:
                send_immediate_error(
                    pending.sock,
                    f"Player alias '{alias}' is already in use. Please choose a different alias.",
                )
                self._close_pending(pending)
                return

        self.pending_sessions.pop(pending.sock, None)
        session = ClientSession(
            sock=pending.sock,
            addr=pending.addr,
            player_id=assigned_id,
            alias=alias,
            status="CONNECTED",
            buffer=pending.buffer,
        )
        self.client_sessions[assigned_id] = session
        self.selector.modify(session.sock, selectors.EVENT_READ, data=session)
        print(f"[SERVER] Client {session.addr} registered as Player {assigned_id} ('{session.alias}').")

        self._handle_connect(session)

    def _handle_reconnection(self, reconnected_sess: ClientSession) -> None:
        """Restores game flow and sends STATE_RESUME to both clients after reconnect."""
        other_id = 2 if reconnected_sess.player_id == 1 else 1
        other_sess = self.client_sessions.get(other_id)

        both_connected = (
            other_sess is not None and other_sess.status == "CONNECTED"
        )

        if both_connected and self.fsm_state == "WAITING_FOR_RECONNECT":
            self.fsm_state = self.paused_from_state or "PLAYER_TURN"
            self.paused_from_state = None
            print(
                f"[SERVER] All players connected. FSM restored to '{self.fsm_state}' "
                f"(Active turn: Player {self.active_player})."
            )

        # Send STATE_RESUME to all currently connected players
        for pid, sess in list(self.client_sessions.items()):
            if sess.status == "CONNECTED" and sess.sock is not None:
                resume_payload = {
                    "message_type": "STATE_RESUME",
                    "player_number": pid,
                    "reconnected_player": reconnected_sess.player_id,
                    "player_id": reconnected_sess.alias,
                    "board": self.board,
                    "active_player": self.active_player,
                    "scores": dict(self.match_scores),
                }
                self._queue_message(sess, resume_payload)

        # If the other player is still disconnected, inform the returning player
        if other_sess is not None and other_sess.status == "TEMPORARILY_DISCONNECTED":
            remaining_grace = max(
                1,
                int(self.grace_period - (time.monotonic() - (other_sess.disconnected_at or time.monotonic()))),
            )
            self._queue_message(
                reconnected_sess,
                {
                    "message_type": "PLAYER_DISCONNECTED",
                    "player_number": other_id,
                    "player_id": other_sess.alias,
                    "grace_period": remaining_grace,
                },
            )

    def _service_client(self, key: selectors.SelectorKey, mask: int) -> None:
        """Services read and queued write events on a registered client socket."""
        session: ClientSession = key.data
        sock = session.sock
        if sock is None:
            return

        if mask & selectors.EVENT_WRITE:
            self._flush_write(session)
            if session.status != "CONNECTED" or session.sock is None:
                return

        if mask & selectors.EVENT_READ:
            try:
                chunk = sock.recv(1024)
            except BlockingIOError:
                return
            except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, OSError) as e:
                print(f"[SERVER] Abrupt socket drop for Player {session.player_id} ('{session.alias}'): {e}")
                self._handle_client_disconnect(session, abrupt=True, intentional=False)
                return

            # TCP EOF detection: 0-byte chunk without DISCONNECT indicates abrupt termination
            if not chunk:
                print(
                    f"[SERVER] TCP EOF received (0-bytes) from Player {session.player_id} ('{session.alias}')."
                )
                self._handle_client_disconnect(session, abrupt=True, intentional=False)
                return

            session.buffer.extend(chunk)
            messages = extract_messages_from_buffer(session.buffer)
            for msg in messages:
                if session.status != "CONNECTED":
                    break
                self._dispatch_message(session, msg)

    def _queue_message(self, session: ClientSession, message: dict) -> bool:
        """Serializes a framed message into the session's write buffer and flushes non-blockingly."""
        if session.sock is None or session.status != "CONNECTED":
            return False
        wire_payload = (json.dumps(message) + "\n").encode("utf-8")
        session.write_buffer.extend(wire_payload)
        return self._flush_write(session)

    def _flush_write(self, session: ClientSession) -> bool:
        """Flushes pending bytes in write_buffer using selectors EVENT_WRITE if kernel buffer is full."""
        if session.sock is None or session.status != "CONNECTED":
            return False

        while session.write_buffer:
            try:
                sent = session.sock.send(session.write_buffer)
                if sent == 0:
                    raise BrokenPipeError("Socket send returned 0 bytes")
                del session.write_buffer[:sent]
            except BlockingIOError:
                # Kernel TCP send buffer temporarily full (e.g., under packet loss); register EVENT_WRITE
                try:
                    self.selector.modify(
                        session.sock, selectors.EVENT_READ | selectors.EVENT_WRITE, data=session
                    )
                except (KeyError, ValueError):
                    pass
                return True
            except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, OSError) as e:
                print(
                    f"[SERVER WARNING] Write failed for Player {session.player_id} ('{session.alias}'): {e}"
                )
                self._handle_client_disconnect(session, abrupt=True, intentional=False)
                return False

        # All buffered bytes sent; ensure selector only monitors EVENT_READ
        try:
            self.selector.modify(session.sock, selectors.EVENT_READ, data=session)
        except (KeyError, ValueError):
            pass
        return True

    def _dispatch_message(self, session: ClientSession, msg: dict) -> None:
        """Processes a single deserialized message from a client according to the FSM."""
        msg_type = msg.get("message_type")
        sender_id = session.player_id

        if msg_type == "MOVE":
            self._handle_move(session, msg)

        elif msg_type == "DISCONNECT":
            print(
                f"[SERVER] Player {sender_id} ('{session.alias}') requested intentional application DISCONNECT."
            )
            self._handle_client_disconnect(session, abrupt=False, intentional=True)

        elif msg_type == "CONNECT":
            # Duplicate CONNECT on an already active session is ignored safely
            pass

        else:
            print(f"[SERVER WARNING] Unrecognized message type '{msg_type}' from Player {sender_id}.")
            self._queue_message(
                session,
                {
                    "message_type": "ERROR",
                    "error_message": f"Unrecognized message_type: '{msg_type}'.",
                },
            )

    def _handle_connect(self, session: ClientSession) -> None:
        """Handles a new CONNECT registration in WAITING_FOR_PLAYERS."""
        sender_id = session.player_id

        if len(self.client_sessions) < 2:
            self.fsm_state = "WAITING_FOR_PLAYERS"
            print(f"[SERVER] Player {sender_id} ('{session.alias}') in lobby. Sending LOBBY_WAIT.")
            self._queue_message(session, {"message_type": "LOBBY_WAIT"})
        elif len(self.client_sessions) == 2:
            print("[SERVER] Both players connected! Transitioning WAITING_FOR_PLAYERS -> GAME_START.")
            self._initiate_game_start()

    def _initiate_game_start(self) -> None:
        """Transitions FSM to GAME_START, assigns roles, resets board, and notifies players."""
        self.fsm_state = "GAME_START"
        self.board = [[0] * BOARD_COLS for _ in range(BOARD_ROWS)]
        self.active_player = self.starting_player

        # Send GAME_START with assigned player number to each client
        for pid, sess in self.client_sessions.items():
            self._queue_message(
                sess,
                {
                    "message_type": "GAME_START",
                    "player_number": pid,
                    "player_id": sess.alias,
                },
            )

        # Transition to PLAYER_TURN and broadcast initial STATE_UPDATE
        self.fsm_state = "PLAYER_TURN"
        print(f"[SERVER] FSM -> PLAYER_TURN. Active turn: Player {self.active_player}.")
        self._broadcast_state_update()

    def _handle_move(self, session: ClientSession, msg: dict) -> None:
        """Validates and processes an active player's MOVE request."""
        sender_id = session.player_id

        # 1. State check (blocks moves while waiting for disconnected opponent)
        if self.fsm_state == "WAITING_FOR_RECONNECT":
            self._queue_message(
                session,
                {
                    "message_type": "ERROR",
                    "error_message": "Game paused while opponent is temporarily disconnected. Waiting for reconnection.",
                },
            )
            return

        if self.fsm_state != "PLAYER_TURN":
            self._queue_message(
                session,
                {
                    "message_type": "ERROR",
                    "error_message": f"Server not accepting moves in state '{self.fsm_state}'.",
                },
            )
            return

        # 2. Turn Enforcement: Verify sender is the active player
        if sender_id != self.active_player:
            print(f"[SERVER WARNING] Out-of-turn MOVE from Player {sender_id} rejected.")
            self._queue_message(
                session,
                {
                    "message_type": "ERROR",
                    "error_message": f"Out of turn move rejected. It is Player {self.active_player}'s turn.",
                },
            )
            return

        # 3. Payload Validation: Ensure column_number exists and is integer (not bool)
        col_input = msg.get("column_number")
        if isinstance(col_input, bool) or not isinstance(col_input, int):
            self._queue_message(
                session,
                {
                    "message_type": "ERROR",
                    "error_message": "Invalid move payload: 'column_number' must be an integer.",
                },
            )
            return

        # 4. Column Boundary Verification: 1 <= col <= 7
        if not (1 <= col_input <= BOARD_COLS):
            self._queue_message(
                session,
                {
                    "message_type": "ERROR",
                    "error_message": f"Invalid column number {col_input}. Must be between 1 and {BOARD_COLS}.",
                },
            )
            return

        col_idx = col_input - 1

        # 5. Column Capacity Verification: Check if top cell is occupied
        if self.board[0][col_idx] != 0:
            print(f"[SERVER] Move rejected for Player {sender_id}: Column {col_input} is full.")
            self._queue_message(
                session,
                {
                    "message_type": "ERROR",
                    "error_message": "Your move's selected column is full.",
                },
            )
            return

        # 6. Apply Move via Gravity Drop
        self.fsm_state = "EVALUATE_MOVE"
        row_placed = drop_piece(self.board, col_idx, sender_id)
        print(
            f"[SERVER] Player {sender_id} ('{session.alias}') placed chip in Col {col_input} (Row {row_placed + 1})."
        )

        # 7. Evaluate Win / Draw / Turn Toggle
        winner = check_winner(self.board)
        draw = is_board_full(self.board) if winner == 0 else False

        if winner != 0:
            self._handle_round_over(winner_id=winner)
        elif draw:
            self._handle_round_over(winner_id=0)  # 0 indicates draw
        else:
            # Switch active turn to other player
            self.active_player = 2 if self.active_player == 1 else 1
            self.fsm_state = "PLAYER_TURN"
            print(f"[SERVER] Turn switched. Active player: Player {self.active_player}.")
            self._broadcast_state_update()

    def _handle_round_over(self, winner_id: int) -> None:
        """Transitions FSM to GAME_OVER, updates scoreboard, and broadcasts outcome."""
        self.fsm_state = "GAME_OVER"
        self.match_scores["rounds_played"] += 1

        if winner_id == 0:
            self.match_scores["draws"] += 1
            print(f"[SERVER] Round {self.match_scores['rounds_played']} ended in a DRAW!")
        else:
            self.match_scores[f"player_{winner_id}_wins"] += 1
            print(
                f"[SERVER] Player {winner_id} WINS Round {self.match_scores['rounds_played']}!"
            )

        game_over_payload = {
            "message_type": "GAME_OVER",
            "final_game_outcome": winner_id,
            "scores": dict(self.match_scores),
        }
        self._broadcast(game_over_payload)

        # FSM CLEANUP: Prepare for next round without severing TCP connections
        self.fsm_state = "CLEANUP"
        self.board = [[0] * BOARD_COLS for _ in range(BOARD_ROWS)]
        self.starting_player = 2 if self.starting_player == 1 else 1
        self.active_player = self.starting_player

        if len(self.client_sessions) == 2 and all(
            s.status == "CONNECTED" for s in self.client_sessions.values()
        ):
            self.fsm_state = "PLAYER_TURN"
            print(
                f"[SERVER] Starting Round {self.match_scores['rounds_played'] + 1}. "
                f"Active player: Player {self.active_player}."
            )
            self._broadcast_state_update()
        else:
            self.fsm_state = "WAITING_FOR_PLAYERS"

    def _close_session_socket(self, session: ClientSession) -> None:
        """Unregisters and closes a ClientSession's current socket without deleting the session."""
        if session.sock is not None:
            try:
                self.selector.unregister(session.sock)
            except (KeyError, ValueError):
                pass
            try:
                session.sock.close()
            except OSError:
                pass
            session.sock = None
        session.buffer.clear()
        session.write_buffer.clear()

    def _handle_client_disconnect(
        self, session: ClientSession, abrupt: bool, intentional: bool = False
    ) -> None:
        """
        Handles client disconnection:
        - Intentional DISCONNECT ('q') during an active match awards immediate forfeit win.
        - Abrupt drop during an active match preserves state in TEMPORARILY_DISCONNECTED
          for the grace period so the client can reconnect with STATE_RESUME.
        """
        disc_id = session.player_id
        other_id = 2 if disc_id == 1 else 1

        self._close_session_socket(session)

        in_active_game = self.fsm_state in (
            "GAME_START",
            "PLAYER_TURN",
            "EVALUATE_MOVE",
            "WAITING_FOR_RECONNECT",
        )

        # Case 1: Abrupt disconnect during an active match -> preserve state for grace period
        if not intentional and in_active_game:
            session.status = "TEMPORARILY_DISCONNECTED"
            session.disconnected_at = time.monotonic()

            if self.fsm_state != "WAITING_FOR_RECONNECT":
                self.paused_from_state = self.fsm_state
                self.fsm_state = "WAITING_FOR_RECONNECT"

            print(
                f"[SERVER] Player {disc_id} ('{session.alias}') marked TEMPORARILY_DISCONNECTED "
                f"(Abrupt: {abrupt})."
            )
            print(
                f"[SERVER] Preserving game state (board, scores, active turn=Player {self.active_player}) "
                f"for {self.grace_period:g}s grace period."
            )

            other_sess = self.client_sessions.get(other_id)
            if other_sess is not None and other_sess.status == "CONNECTED":
                self._queue_message(
                    other_sess,
                    {
                        "message_type": "PLAYER_DISCONNECTED",
                        "player_number": disc_id,
                        "player_id": session.alias,
                        "grace_period": int(self.grace_period),
                    },
                )
            return

        # Case 2: Intentional DISCONNECT or lobby disconnect -> immediate teardown/forfeit
        print(f"[SERVER] Cleaning up session for Player {disc_id} ('{session.alias}') (Intentional: {intentional}).")
        self.client_sessions.pop(disc_id, None)

        if in_active_game:
            other_sess = self.client_sessions.get(other_id)
            if other_sess is not None:
                if other_sess.status == "CONNECTED":
                    self._award_forfeit_and_reset(winner_sess=other_sess, loser_id=disc_id)
                    return
                else:
                    # Other player was already temporarily disconnected
                    self._close_session_socket(other_sess)
                    self.client_sessions.pop(other_id, None)

        self.board = [[0] * BOARD_COLS for _ in range(BOARD_ROWS)]
        self.paused_from_state = None
        self.fsm_state = "WAITING_FOR_PLAYERS"
        print(f"[SERVER] FSM reset to '{self.fsm_state}'. Waiting for players.")

    def _check_reconnect_timeouts(self) -> None:
        """Expires TEMPORARILY_DISCONNECTED sessions once the grace period elapses."""
        if self.fsm_state != "WAITING_FOR_RECONNECT":
            return

        now = time.monotonic()
        expired_ids = [
            pid
            for pid, sess in self.client_sessions.items()
            if sess.status == "TEMPORARILY_DISCONNECTED"
            and sess.disconnected_at is not None
            and (now - sess.disconnected_at) >= self.grace_period
        ]

        if not expired_ids:
            return

        for pid in expired_ids:
            sess = self.client_sessions.pop(pid, None)
            if sess:
                print(
                    f"[SERVER] Reconnection grace period ({self.grace_period:g}s) expired for "
                    f"Player {pid} ('{sess.alias}')."
                )

        # If one player remains connected, award forfeit win and reset room
        if len(self.client_sessions) == 1:
            remaining_sess = next(iter(self.client_sessions.values()))
            loser_id = 2 if remaining_sess.player_id == 1 else 1
            if remaining_sess.status == "CONNECTED":
                self._award_forfeit_and_reset(winner_sess=remaining_sess, loser_id=loser_id)
                return
            self._close_session_socket(remaining_sess)
            self.client_sessions.clear()

        self.board = [[0] * BOARD_COLS for _ in range(BOARD_ROWS)]
        self.paused_from_state = None
        self.fsm_state = "WAITING_FOR_PLAYERS"
        print(f"[SERVER] All disconnected sessions expired. FSM reset to '{self.fsm_state}'.")

    def _award_forfeit_and_reset(self, winner_sess: ClientSession, loser_id: int) -> None:
        """Awards forfeit win to the connected opponent, sends GAME_OVER, and resets room."""
        winner_id = winner_sess.player_id
        print(
            f"[SERVER] Player {winner_id} ('{winner_sess.alias}') awarded victory by forfeit "
            f"due to Player {loser_id} disconnect."
        )
        self.match_scores["rounds_played"] += 1
        self.match_scores[f"player_{winner_id}_wins"] += 1

        # Deliver GAME_OVER cleanly before closing remaining socket
        if winner_sess.sock is not None:
            payload = (
                json.dumps(
                    {
                        "message_type": "GAME_OVER",
                        "final_game_outcome": winner_id,
                        "scores": dict(self.match_scores),
                    }
                )
                + "\n"
            ).encode("utf-8")
            try:
                winner_sess.sock.settimeout(0.5)
                winner_sess.sock.sendall(winner_sess.write_buffer + payload)
            except OSError:
                pass

        self._close_session_socket(winner_sess)
        self.client_sessions.pop(winner_id, None)
        self.board = [[0] * BOARD_COLS for _ in range(BOARD_ROWS)]
        self.paused_from_state = None
        self.fsm_state = "WAITING_FOR_PLAYERS"
        print(f"[SERVER] FSM reset to '{self.fsm_state}'. Waiting for opponent.")

    def _broadcast_state_update(self) -> None:
        """Broadcasts current board state and active player turn to all connected clients."""
        payload = {
            "message_type": "STATE_UPDATE",
            "board": self.board,
            "active_player": self.active_player,
        }
        self._broadcast(payload)

    def _broadcast(self, payload: dict) -> None:
        """Transmits a framed message to all connected client sessions."""
        for pid, session in list(self.client_sessions.items()):
            if session.status == "CONNECTED":
                self._queue_message(session, payload)

    def _cleanup_all(self) -> None:
        """Tears down all active sockets and selector registrations upon server exit."""
        print("[SERVER] Closing all client sockets and server listening port...")
        for pending in list(self.pending_sessions.values()):
            self._close_pending(pending)
        self.pending_sessions.clear()

        for session in list(self.client_sessions.values()):
            self._close_session_socket(session)
        self.client_sessions.clear()

        if self.server_sock:
            try:
                self.selector.unregister(self.server_sock)
            except Exception:
                pass
            try:
                self.server_sock.close()
            except Exception:
                pass

        try:
            self.selector.close()
        except Exception:
            pass
        print("[SERVER] Cleanup complete. Server terminated cleanly.")


def parse_arguments() -> argparse.Namespace:
    """Parses command-line arguments according to Sprint 3-5 specifications."""
    parser = CustomArgumentParser(
        description="Connect Four Authoritative Game Server (CS 457)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Example Usage:\n"
            "  python3 server.py -p 4570\n"
            "  python3 server.py -p 8080 -g 60\n"
        ),
    )
    parser.add_argument(
        "-p",
        "--port",
        type=validate_port,
        required=True,
        help="Listening port number (required, valid range: 1024-65535)",
    )
    parser.add_argument(
        "-g",
        "--grace-period",
        type=validate_grace_period,
        default=DEFAULT_RECONNECT_GRACE_SECONDS,
        help=f"Reconnection grace period in seconds (default: {int(DEFAULT_RECONNECT_GRACE_SECONDS)}s)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_arguments()
    server = ConnectFourServer(
        host="0.0.0.0", port=args.port, grace_period=args.grace_period
    )
    server.start()


if __name__ == "__main__":
    main()
