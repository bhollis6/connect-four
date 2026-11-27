# Server Concurrency & Behavioral Architecture Specification

**Project:** Connect Four Networked Game Server  
**Course:** CS 457 - Computer Networks  
**Author:** Braden Hollis  
**Target Environment:** Cisco Modeling Labs (CML) - 2 Clients (`bh-Client1`, `bh-Client2`), 1 Server (`bh-Server` / `server.hollis.edu`)

---

## 1. Server Concurrency Architecture & Connection Lifecycle

### 1.1 Concurrency Model Selection

- **Chosen Architecture:** Single-Threaded Non-Blocking I/O Multiplexing (`selectors` module in Python)
- **Model Justification:**
  - Eliminates race conditions, mutex locks, and deadlocks by executing all I/O events and state mutations sequentially on a single thread.
  - Minimizes OS thread/context-switching overhead on lightweight CML Alpine Linux nodes.
  - Supports periodic timeout checks (`selector.select(timeout=0.5)`) to expire reconnection grace timers cleanly without spawning background timer threads.

### 1.2 Socket Servicing & Non-Blocking Mechanics

- **Non-Blocking Mode:** Listening and client sockets use `sock.setblocking(False)`.
- **Pending Handshake Stage (`PendingSession`):** New TCP connections are initially registered as `PendingSession` objects until their `CONNECT` frame identifies whether they are a returning player reconnecting with an alias or a new lobby participant.
- **Per-Session Read & Write Buffers:** Each `ClientSession` maintains:
  - `buffer` (`bytearray`): Accumulates incoming TCP chunks until `\n` delimiters are reached.
  - `write_buffer` (`bytearray`): Queues outgoing framed JSON bytes and dynamically registers `selectors.EVENT_WRITE` if a `BlockingIOError` occurs under degraded/congested CML links.

### 1.3 Complete Connection Lifecycle

1. **Listening & Bind:** Binds TCP socket (`AF_INET`, `SOCK_STREAM`) with `SO_REUSEADDR` to `0.0.0.0:<port>`, sets non-blocking, registers `EVENT_READ` with `DefaultSelector`.
2. **Client Registration & Lobbying:** First client sends `CONNECT` with `player_id` alias and receives `LOBBY_WAIT`. Second client sends `CONNECT`, triggering `GAME_START` and initial `STATE_UPDATE`.
3. **Active Game Loop Servicing:** `selector.select(timeout=0.5)` dispatches reads/writes atomically. Validated moves mutate `board`, toggle `active_player`, and broadcast `STATE_UPDATE`.
4. **Round Completion & Score Synchronization:** Win/draw increments `match_scores`, broadcasts `GAME_OVER`, resets `board`, alternates `starting_player`, and starts the next round without dropping connections.
5. **Teardown & Stateful Reconnection:**
   - **Intentional Quit (`DISCONNECT`):** Immediate forfeit `GAME_OVER`, socket closure, and reset to `WAITING_FOR_PLAYERS`.
   - **Abrupt Drop (`ConnectionResetError`, `BrokenPipeError`, unexpected EOF):** Marks session `TEMPORARILY_DISCONNECTED`, preserves `board`, `match_scores`, and `active_player` for the 60-second grace period, notifies opponent (`PLAYER_DISCONNECTED`), and restores both clients via `STATE_RESUME` when the returning alias reconnects.

---

## 2. State Isolation Inventory

| Shared Resource    | Data Type / Structure               | Description & Role                                                      |
| :----------------- | :---------------------------------- | :---------------------------------------------------------------------- |
| `board`            | `List[List[int]]` (6 rows x 7 cols) | Current state of the grid (`0` = empty, `1` = Player 1, `2` = Player 2). |
| `active_player`    | `int` (`1` or `2`)                  | Tracks whose turn it is to drop a piece.                                |
| `pending_sessions` | `dict[socket, PendingSession]`      | Holds newly accepted TCP sockets awaiting `CONNECT` alias handshake.    |
| `client_sessions`  | `dict[int, ClientSession]`          | Maps player IDs (`1`, `2`) to sockets, aliases, status, and buffers.    |
| `match_scores`     | `dict`                              | Tracks `player_1_wins`, `player_2_wins`, `draws`, `rounds_played`.      |
| `fsm_state`        | `str`                               | Tracks current FSM state (including `WAITING_FOR_RECONNECT`).           |

---

## 3. Sequence Diagram: Move Validation & Stateful Reconnection Flow

```mermaid
sequenceDiagram
    autonumber
    actor C1 as Client 1 (Alice / Player 1)
    participant S as Game Server (Selector Event Loop)
    actor C2 as Client 2 (Bob / Player 2)

    Note over S: FSM: PLAYER_TURN | Active Turn: Player 1

    C1->>S: MOVE (column_number: 4)
    alt Valid Move
        Note over S: Validate turn, bounds (1-7), capacity<br/>Drop chip & switch active_player = 2
        S-->>C1: STATE_UPDATE (board, active_player: 2)
        S-->>C2: STATE_UPDATE (board, active_player: 2)
    else Out-of-Turn / Full Column
        S-->>C1: ERROR ("Out of turn..." or "Column full")
    end

    rect rgb(255, 244, 229)
        Note over C1,C2: Sprint 5: Abrupt Disconnect & Stateful Reconnection
        C1-xS: ConnectionResetError / Ctrl+C / EOF
        Note over S: Mark Alice TEMPORARILY_DISCONNECTED<br/>Preserve board, scores, active_player for 60s<br/>FSM: WAITING_FOR_RECONNECT
        S-->>C2: PLAYER_DISCONNECTED (player_id: "Alice", grace_period: 60)

        C1->>S: New TCP Connection + CONNECT (player_id: "Alice")
        Note over S: Match alias "Alice" -> re-attach socket<br/>Restore FSM: PLAYER_TURN
        S-->>C1: STATE_RESUME (player_number: 1, board, active_player: 2, scores)
        S-->>C2: STATE_RESUME (player_number: 2, board, active_player: 2, scores)
    end
```
