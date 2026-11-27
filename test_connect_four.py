#!/usr/bin/env python3
"""
Comprehensive Automated Test Suite for Connect Four (Sprint 3 & Sprint 5)
Validates:
1. CLI Argument Parsing and Usage Guidance (-h, -i, -p, -n, -g, missing args, port bounds)
2. DNS Resolution Exception Handling (socket.gaierror handling)
3. TCP Stream Framing & Live Multiplayer FSM Validation (turns, out-of-turn, intentional DISCONNECT)
4. Sprint 5 Stateful Disconnect & Reconnect Recovery (TEMPORARILY_DISCONNECTED, STATE_RESUME,
   alias protection, score/board preservation, and grace-period timeout expiration)
"""

import json
import socket
import subprocess
import sys
import time
from typing import List


def send_msg(s: socket.socket, msg: dict) -> None:
    s.sendall((json.dumps(msg) + "\n").encode("utf-8"))


def recv_msgs(s: socket.socket, buf: bytearray, timeout: float = 3.0) -> List[dict]:
    s.settimeout(timeout)
    while True:
        pos = buf.find(b"\n")
        if pos != -1:
            frame = buf[:pos]
            del buf[: pos + 1]
            return [json.loads(frame.decode("utf-8"))]
        chunk = s.recv(1024)
        if not chunk:
            return []
        buf.extend(chunk)


def test_server_cli() -> None:
    print("\n--- TEST 1: Server CLI Argument Parsing ---")
    res_h = subprocess.run([sys.executable, "server.py", "-h"], capture_output=True, text=True)
    assert res_h.returncode == 0, f"server.py -h failed: {res_h.stderr}"
    assert "-p" in res_h.stdout and "-g" in res_h.stdout
    print("  [PASS] server.py -h displays help (-p and -g).")

    res_missing = subprocess.run([sys.executable, "server.py"], capture_output=True, text=True)
    assert res_missing.returncode != 0
    assert "required" in res_missing.stderr.lower()
    print("  [PASS] server.py missing -p displays helpful error syntax.")

    res_inv_port = subprocess.run([sys.executable, "server.py", "-p", "80"], capture_output=True, text=True)
    assert res_inv_port.returncode != 0
    assert "Traceback" not in res_inv_port.stderr
    print("  [PASS] server.py rejects port < 1024 without traceback.")


def test_client_cli() -> None:
    print("\n--- TEST 2: Client CLI Argument Parsing ---")
    res_h = subprocess.run([sys.executable, "client.py", "-h"], capture_output=True, text=True)
    assert res_h.returncode == 0, f"client.py -h failed: {res_h.stderr}"
    assert "-i" in res_h.stdout and "-p" in res_h.stdout and "-n" in res_h.stdout
    print("  [PASS] client.py -h displays help (-i, -p, -n).")

    res_missing = subprocess.run([sys.executable, "client.py", "-i", "localhost"], capture_output=True, text=True)
    assert res_missing.returncode != 0
    print("  [PASS] client.py missing -p displays error syntax.")

    res_inv_port = subprocess.run(
        [sys.executable, "client.py", "-i", "localhost", "-p", "70000"],
        capture_output=True,
        text=True,
    )
    assert res_inv_port.returncode != 0
    assert "Traceback" not in res_inv_port.stderr
    print("  [PASS] client.py rejects port > 65535 without traceback.")


def test_client_dns_error() -> None:
    print("\n--- TEST 3: Client DNS Resolution Exception Handling (socket.gaierror) ---")
    res = subprocess.run(
        [sys.executable, "client.py", "-i", "this.domain.does.not.exist.invalid", "-p", "4570", "-n", "Alice"],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 1, f"Expected returncode 1, got {res.returncode}"
    assert "Unable to resolve DNS hostname" in res.stdout
    assert "Traceback" not in res.stderr and "Traceback" not in res.stdout
    print("  [PASS] client.py catches socket.gaierror gracefully with exit code 1.")


def test_intentional_disconnect_forfeit() -> None:
    print("\n--- TEST 4: Live Gameplay, Out-of-Turn Rejection & Intentional DISCONNECT ---")
    TEST_PORT = 4575
    server_proc = subprocess.Popen(
        [sys.executable, "server.py", "-p", str(TEST_PORT)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(0.4)

    try:
        s1 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s1.connect(("127.0.0.1", TEST_PORT))
        buf1 = bytearray()
        send_msg(s1, {"message_type": "CONNECT", "player_id": "Alice"})
        m1 = recv_msgs(s1, buf1)[0]
        assert m1["message_type"] == "LOBBY_WAIT"
        print("  [PASS] Client 1 connected and received LOBBY_WAIT.")

        s2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s2.connect(("127.0.0.1", TEST_PORT))
        buf2 = bytearray()
        send_msg(s2, {"message_type": "CONNECT", "player_id": "Bob"})

        start1 = recv_msgs(s1, buf1)[0]
        start2 = recv_msgs(s2, buf2)[0]
        assert start1["message_type"] == "GAME_START" and start1["player_number"] == 1
        assert start2["message_type"] == "GAME_START" and start2["player_number"] == 2
        print("  [PASS] Both clients received GAME_START with roles 1 and 2.")

        up1 = recv_msgs(s1, buf1)[0]
        up2 = recv_msgs(s2, buf2)[0]
        assert up1["message_type"] == "STATE_UPDATE" and up1["active_player"] == 1
        assert up2["message_type"] == "STATE_UPDATE" and up2["active_player"] == 1
        print("  [PASS] Initial STATE_UPDATE broadcast received by both clients.")

        # Out-of-turn rejection
        send_msg(s2, {"message_type": "MOVE", "column_number": 4})
        err2 = recv_msgs(s2, buf2)[0]
        assert err2["message_type"] == "ERROR" and "Out of turn" in err2["error_message"]
        print("  [PASS] Out-of-turn move properly rejected with ERROR.")

        # 3 turns of gameplay
        send_msg(s1, {"message_type": "MOVE", "column_number": 4})
        up1 = recv_msgs(s1, buf1)[0]
        up2 = recv_msgs(s2, buf2)[0]
        assert up1["board"][5][3] == 1 and up1["active_player"] == 2

        send_msg(s2, {"message_type": "MOVE", "column_number": 4})
        up1 = recv_msgs(s1, buf1)[0]
        up2 = recv_msgs(s2, buf2)[0]
        assert up1["board"][4][3] == 2 and up1["active_player"] == 1

        send_msg(s1, {"message_type": "MOVE", "column_number": 3})
        up1 = recv_msgs(s1, buf1)[0]
        up2 = recv_msgs(s2, buf2)[0]
        assert up1["board"][5][2] == 1 and up1["active_player"] == 2
        print("  [PASS] 3 turns completed with gravity drop and turn synchronization.")

        # Intentional DISCONNECT ('q') triggers immediate forfeit
        send_msg(s2, {"message_type": "DISCONNECT"})
        over1 = recv_msgs(s1, buf1)[0]
        assert over1["message_type"] == "GAME_OVER" and over1["final_game_outcome"] == 1
        assert over1["scores"]["player_1_wins"] == 1
        print("  [PASS] Intentional DISCONNECT awards immediate forfeit victory.")

        s1.close()
        s2.close()
    finally:
        server_proc.terminate()
        server_proc.wait()


def test_stateful_reconnect_and_resume() -> None:
    print("\n--- TEST 5: Sprint 5 Stateful Disconnect & Reconnect Recovery ---")
    TEST_PORT = 4576
    server_proc = subprocess.Popen(
        [sys.executable, "server.py", "-p", str(TEST_PORT), "-g", "10"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(0.4)

    try:
        s1 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s1.connect(("127.0.0.1", TEST_PORT))
        buf1 = bytearray()
        send_msg(s1, {"message_type": "CONNECT", "player_id": "Alice"})
        assert recv_msgs(s1, buf1)[0]["message_type"] == "LOBBY_WAIT"

        s2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s2.connect(("127.0.0.1", TEST_PORT))
        buf2 = bytearray()
        send_msg(s2, {"message_type": "CONNECT", "player_id": "Bob"})

        assert recv_msgs(s1, buf1)[0]["message_type"] == "GAME_START"
        assert recv_msgs(s2, buf2)[0]["message_type"] == "GAME_START"
        assert recv_msgs(s1, buf1)[0]["message_type"] == "STATE_UPDATE"
        assert recv_msgs(s2, buf2)[0]["message_type"] == "STATE_UPDATE"

        # Play Round 1 where Alice (Player 1) wins vertically in Col 1
        moves_p1 = [1, 1, 1, 1]
        moves_p2 = [2, 2, 2]
        for i in range(3):
            send_msg(s1, {"message_type": "MOVE", "column_number": moves_p1[i]})
            recv_msgs(s1, buf1)
            recv_msgs(s2, buf2)
            send_msg(s2, {"message_type": "MOVE", "column_number": moves_p2[i]})
            recv_msgs(s1, buf1)
            recv_msgs(s2, buf2)

        # Winning move for Alice
        send_msg(s1, {"message_type": "MOVE", "column_number": 1})
        over1 = recv_msgs(s1, buf1)[0]
        over2 = recv_msgs(s2, buf2)[0]
        assert over1["message_type"] == "GAME_OVER" and over1["final_game_outcome"] == 1
        assert over1["scores"]["player_1_wins"] == 1 and over1["scores"]["rounds_played"] == 1

        # Round 2 starts automatically with Player 2 (Bob) going first
        r2_1 = recv_msgs(s1, buf1)[0]
        r2_2 = recv_msgs(s2, buf2)[0]
        assert r2_1["message_type"] == "STATE_UPDATE" and r2_1["active_player"] == 2
        print("  [PASS] Round 1 won by Alice; Round 2 started with preserved scores.")

        # Bob plays Col 4, Alice plays Col 5
        send_msg(s2, {"message_type": "MOVE", "column_number": 4})
        recv_msgs(s1, buf1)
        recv_msgs(s2, buf2)
        send_msg(s1, {"message_type": "MOVE", "column_number": 5})
        u1 = recv_msgs(s1, buf1)[0]
        u2 = recv_msgs(s2, buf2)[0]
        assert u1["active_player"] == 2 and u1["board"][5][3] == 2 and u1["board"][5][4] == 1

        # ABRUPT DISCONNECT: Alice's socket drops mid-Round 2
        s1.close()

        # Bob must receive PLAYER_DISCONNECTED notice (NOT GAME_OVER!)
        disc_notice = recv_msgs(s2, buf2)[0]
        assert disc_notice["message_type"] == "PLAYER_DISCONNECTED"
        assert disc_notice["player_number"] == 1 and disc_notice["player_id"] == "Alice"
        print("  [PASS] Abrupt drop marked Alice TEMPORARILY_DISCONNECTED; Bob notified.")

        # Bob trying to move while paused returns ERROR
        send_msg(s2, {"message_type": "MOVE", "column_number": 4})
        pause_err = recv_msgs(s2, buf2)[0]
        assert pause_err["message_type"] == "ERROR" and "temporarily disconnected" in pause_err["error_message"].lower()
        print("  [PASS] Moves blocked safely while game is paused for reconnection.")

        # Wrong alias intruder ('Eve') must be rejected
        s_intruder = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s_intruder.connect(("127.0.0.1", TEST_PORT))
        buf_int = bytearray()
        send_msg(s_intruder, {"message_type": "CONNECT", "player_id": "Eve"})
        err_int = recv_msgs(s_intruder, buf_int)[0]
        assert err_int["message_type"] == "ERROR"
        s_intruder.close()
        print("  [PASS] Intruder with non-matching alias rejected.")

        # Alice reconnects with her alias 'Alice'
        s1_new = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s1_new.connect(("127.0.0.1", TEST_PORT))
        buf1_new = bytearray()
        send_msg(s1_new, {"message_type": "CONNECT", "player_id": "Alice"})

        # Both Alice and Bob receive STATE_RESUME with full state intact
        res1 = recv_msgs(s1_new, buf1_new)[0]
        res2 = recv_msgs(s2, buf2)[0]
        assert res1["message_type"] == "STATE_RESUME"
        assert res2["message_type"] == "STATE_RESUME"
        assert res1["player_number"] == 1 and res2["player_number"] == 2
        assert res1["active_player"] == 2 and res2["active_player"] == 2
        assert res1["board"][5][3] == 2 and res1["board"][5][4] == 1
        assert res1["scores"]["player_1_wins"] == 1 and res1["scores"]["rounds_played"] == 1
        print("  [PASS] Both clients received STATE_RESUME with preserved board, turn, and scores.")

        # Gameplay continues seamlessly after resume
        send_msg(s2, {"message_type": "MOVE", "column_number": 4})
        after1 = recv_msgs(s1_new, buf1_new)[0]
        after2 = recv_msgs(s2, buf2)[0]
        assert after1["message_type"] == "STATE_UPDATE" and after1["board"][4][3] == 2
        assert after1["active_player"] == 1
        print("  [PASS] Gameplay resumed seamlessly after reconnection.")

        s1_new.close()
        s2.close()
    finally:
        server_proc.terminate()
        server_proc.wait()


def test_reconnect_grace_timeout() -> None:
    print("\n--- TEST 6: Sprint 5 Reconnection Grace Period Timeout ---")
    TEST_PORT = 4577
    server_proc = subprocess.Popen(
        [sys.executable, "server.py", "-p", str(TEST_PORT), "-g", "1.2"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(0.4)

    try:
        s1 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s1.connect(("127.0.0.1", TEST_PORT))
        buf1 = bytearray()
        send_msg(s1, {"message_type": "CONNECT", "player_id": "Alice"})
        recv_msgs(s1, buf1)

        s2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s2.connect(("127.0.0.1", TEST_PORT))
        buf2 = bytearray()
        send_msg(s2, {"message_type": "CONNECT", "player_id": "Bob"})
        recv_msgs(s1, buf1)
        recv_msgs(s2, buf2)
        recv_msgs(s1, buf1)
        recv_msgs(s2, buf2)

        # Alice disconnects abruptly
        s1.close()
        assert recv_msgs(s2, buf2)[0]["message_type"] == "PLAYER_DISCONNECTED"

        # Wait past 1.2s grace period -> Bob should receive GAME_OVER (forfeit)
        over2 = recv_msgs(s2, buf2, timeout=3.5)[0]
        assert over2["message_type"] == "GAME_OVER" and over2["final_game_outcome"] == 2
        print("  [PASS] Grace period expired cleanly; Bob awarded forfeit victory via GAME_OVER.")
        s2.close()
    finally:
        server_proc.terminate()
        server_proc.wait()


def main() -> None:
    print("=" * 64)
    print(" STARTING SPRINT 3 & SPRINT 5 AUTOMATED VERIFICATION SUITE")
    print("=" * 64)
    test_server_cli()
    test_client_cli()
    test_client_dns_error()
    test_intentional_disconnect_forfeit()
    test_stateful_reconnect_and_resume()
    test_reconnect_grace_timeout()
    print("\n" + "=" * 64)
    print(" ALL SPRINT 3 & SPRINT 5 TESTS PASSED PERFECTLY!")
    print("=" * 64)


if __name__ == "__main__":
    main()
