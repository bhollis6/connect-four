# Sprint 5: Combined Impairment, Stateful Reconnection & Architectural Report

**Student Name:** Braden Hollis  
**Course:** CS 457 - Computer Networks  
**Project:** Connect Four CLI Networked Game (`server.hollis.edu`)  
**Repository:** https://github.com/bhollis6/connect-four  

---

## Part A: Impairment & Stateful Reconnection Testing

### 1. CML Link Condition Parameters

Artificial network impairments were applied in Cisco Modeling Labs (CML) directly to the Subnet C link connecting **`bh-R1` (`GigabitEthernet0/3`)** to **`bh-Server` (`eth0`)**, subjecting all cross-subnet game traffic from `bh-Client1` (`192.168.10.2`) and `bh-Client2` (`192.168.11.2`) to consistent delay, jitter, and packet drops:

* **Latency:** `150 ms` *(within required 100ms–250ms range)*
* **Jitter:** `20 ms`
* **Packet Loss Rate:** `8 %` *(within required 5%–10% range)*
* **Bandwidth Limit:** `0 kbps` (unthrottled)
* **Status:** Enabled (`APPLY`)

![CML Link Condition Parameters on Gi0/3 to bh-Server](images/link_condition.PNG)

*Figure 1: CML Workbench Link Condition settings applied to `bh-R1 (Gi0/3) <-> bh-Server (eth0)` confirming 150 ms latency, 20 ms jitter, and 8% packet loss.*

---

### 2. Wireshark Link Degradation Analysis (`sprint_5_degraded_network.pcap`)

Packet capture [`sprint_5_degraded_network.pcap`](./sprint_5_degraded_network.pcap) was recorded on the impaired `Gi0/3 <-> eth0` link while running `server.py` (`192.168.20.100:8080`) with `bh-Client1` (`192.168.10.2`, Alice) and `bh-Client2` (`192.168.11.2`, Bob) playing through a full round, abrupt disconnection, and `STATE_RESUME` reconnection.

#### 2.1 TCP Retransmissions (`tcp.analysis.retransmission`)

![Wireshark TCP Retransmissions Filter](images/tcp_retrans.PNG)

*Figure 2: Wireshark filtered on `tcp.analysis.retransmission`, isolating three retransmitted frames (`19`, `21`, and `125`). In **Frame 125**, `bh-Server` (`192.168.20.100:8080`) retransmits the 353-byte `STATE_RESUME` JSON payload to `bh-Client2` (`192.168.11.2:44354`) after packet loss prevented acknowledgment of Frame 122. Annotations highlight `[Expert Info (Note/Sequence): This frame is a (suspected) retransmission]` (blue arrow), the `584.056000 milliseconds` RTO (red underline), and `[RTO based on delta from frame: 122]` (green underline).*

#### 2.2 TCP Duplicate ACKs (`tcp.analysis.duplicate_ack`) & Out-of-Order Analysis

![Wireshark TCP Duplicate ACK Filter](images/dup_ack.PNG)

*Figure 3: Wireshark filtered on `tcp.analysis.duplicate_ack`, isolating **Frame 24** (`[TCP Dup ACK 22#1]`) sent from `bh-Client2` (`192.168.11.2:44354`) to `bh-Server` (`192.168.20.100:8080`). Annotations highlight `Sequence Number: 49 (relative sequence number)` (blue underline), `Acknowledgment Number: 1 (relative ack number)` (red underline), and `[This is a TCP duplicate ack]` inside `[TCP Analysis Flags]` (`[Duplicate ACK #: 1]`, `[Duplicate to the ACK in frame: 22]`) (purple arrow). Frame 21 (the server's retransmitted `SYN, ACK`, sent at `42.727 s`) traversed the impaired link and reached `bh-Client2` after `bh-Client2` had already transmitted Frame 22 (`ACK`, `42.847 s`) and Frame 23 (`CONNECT`), causing `bh-Client2` to emit Frame 24 (`42.892 s`). (`tcp.analysis.out_of_order` returned 0 frames because the turn-based Connect Four protocol sends single small JSON segments of 45–353 bytes rather than multi-segment bulk bursts.)*

#### 2.3 TCP Timeouts & RTT Delay Analysis

![Wireshark TCP Timeouts and Delta Delay Analysis](images/timeouts_and_delay.PNG)

*Figure 4: Wireshark filtered on `tcp.stream == 1` (`bh-Client2` $\leftrightarrow$ `bh-Server`, Frames `94–136`) with **Time Display Format** set to **Seconds Since Previous Displayed Packet**. Annotations highlight the `Time` inter-packet delta column (blue rectangle) showing normal impaired stream exchanges of **`0.132 s` to `0.189 s`** (consistent with measured `tcp.analysis.ack_rtt` values of **`139–189 ms`** under 150 ms latency + 20 ms jitter), `[Time since previous frame in this TCP stream: 584.056000 milliseconds]` in `[Timestamps]` (purple underline) isolating Frame 125's RTO timeout before recovery, and `[iRTT: 289.490000 milliseconds]` in `[SEQ/ACK analysis]` (red arrow) reflecting the initial 3-way handshake RTT estimate.*

---

### 3. Stateful Reconnection Console Logs

The following live CML screenshots and terminal transcripts demonstrate Round 1 completion (`Alice` wins vertically in Column 1), an abrupt `Ctrl+C` disconnection by `bh-Client1` mid-Round 2, 60-second state preservation (`TEMPORARILY_DISCONNECTED`), and seamless `STATE_RESUME` reconnection without losing board state, scores, or turn order.

#### 3.1 Abrupt Disconnection Across All Three CML Nodes

![Live CML Consoles Showing Abrupt Disconnection](images/client_and_server_showing_abrupt_disconnection.PNG)

*Figure 5: Side-by-side CML consoles (`BH-SERVER` at `192.168.20.100`, `BH-CLIENT1` at `192.168.10.2`, `BH-CLIENT2` at `192.168.11.2`) during abrupt `Ctrl+C` termination on `BH-CLIENT1` mid-Round 2. `BH-SERVER` detects TCP EOF (`0-bytes`), marks Alice `TEMPORARILY_DISCONNECTED`, and preserves the match, while `BH-CLIENT2` immediately displays `PLAYER_DISCONNECTED`.*

#### 3.2 Server State Preservation & Re-Attachment Logs (`BH-SERVER`)

![Server Console Logs Showing Preserved State and Reconnection](images/server_console_logs_showing_state_is_preserved.PNG)

*Figure 6: `BH-SERVER` (`python3 server.py -p 8080`) confirming state preservation (`Preserving game state (board, scores, active turn=Player 1) for 60s grace period.`, underlined in red), socket re-attachment when Alice reconnects from `('192.168.10.2', 39656)`, FSM restoration to `PLAYER_TURN`, and continued gameplay in Column 3.*

```text
bh-Server:~/connect-four# python3 server.py -p 8080
============================================================
 Connect Four Authoritative Game Server
 Listening on: 0.0.0.0:8080 (All network interfaces)
 Concurrency Model: Non-Blocking I/O Multiplexing (`selectors`)
 Reconnect Grace Period: 60s
 Initial State: WAITING_FOR_PLAYERS
============================================================
[SERVER] Incoming TCP connection from ('192.168.10.2', 57294). Awaiting CONNECT handshake.
[SERVER] Client ('192.168.10.2', 57294) registered as Player 1 ('Alice').
[SERVER] Player 1 ('Alice') in lobby. Sending LOBBY_WAIT.
[SERVER] Incoming TCP connection from ('192.168.11.2', 40810). Awaiting CONNECT handshake.
[SERVER] Client ('192.168.11.2', 40810) registered as Player 2 ('Bob').
[SERVER] Both players connected! Transitioning WAITING_FOR_PLAYERS -> GAME_START.
[SERVER] FSM -> PLAYER_TURN. Active turn: Player 1.
[SERVER] Player 1 ('Alice') placed chip in Col 1 (Row 6).
[SERVER] Turn switched. Active player: Player 2.
[SERVER] Player 2 ('Bob') placed chip in Col 2 (Row 6).
[SERVER] Turn switched. Active player: Player 1.
[SERVER] Player 1 ('Alice') placed chip in Col 1 (Row 5).
[SERVER] Turn switched. Active player: Player 2.
[SERVER] Player 2 ('Bob') placed chip in Col 2 (Row 5).
[SERVER] Turn switched. Active player: Player 1.
[SERVER] Player 1 ('Alice') placed chip in Col 1 (Row 4).
[SERVER] Turn switched. Active player: Player 2.
[SERVER] Player 2 ('Bob') placed chip in Col 2 (Row 4).
[SERVER] Turn switched. Active player: Player 1.
[SERVER] Player 1 ('Alice') placed chip in Col 1 (Row 3).
[SERVER] Player 1 WINS Round 1!
[SERVER] Starting Round 2. Active player: Player 2.
[SERVER] Player 2 ('Bob') placed chip in Col 4 (Row 6).
[SERVER] Turn switched. Active player: Player 1.
[SERVER] Player 1 ('Alice') placed chip in Col 5 (Row 6).
[SERVER] Turn switched. Active player: Player 2.
[SERVER] Player 2 ('Bob') placed chip in Col 4 (Row 5).
[SERVER] Turn switched. Active player: Player 1.
[SERVER] TCP EOF received (0-bytes) from Player 1 ('Alice').
[SERVER] Player 1 ('Alice') marked TEMPORARILY_DISCONNECTED (Abrupt: True).
[SERVER] Preserving game state (board, scores, active turn=Player 1) for 60s grace period.
[SERVER] Incoming TCP connection from ('192.168.10.2', 39656). Awaiting CONNECT handshake.
[SERVER] Returning player 'Alice' (Player 1) reconnected from ('192.168.10.2', 39656)!
[SERVER] All players connected. FSM restored to 'PLAYER_TURN' (Active turn: Player 1).
[SERVER] Player 1 ('Alice') placed chip in Col 3 (Row 6).
[SERVER] Turn switched. Active player: Player 2.
```

#### 3.3 Client Resumption Without State Loss (`STATE_RESUME`)

![Both Clients Resuming Seamless Gameplay via STATE_RESUME](images/state_resume_without_loss.PNG)

*Figure 7: `BH-CLIENT1` (`Alice`, `192.168.10.2`) reconnecting to `192.168.20.100:8080` and both clients receiving `SESSION RESUMED (STATE_RESUME)`. The preserved scoreboard (`Player 1 (X) Wins: 1`, `Total Rounds: 1`), Round 2 board (`O` in Col 4 Rows 5–6, `X` in Col 5 Row 6), and active turn prompt (`>>> YOUR TURN! (Player 1 - 'X')`) are restored seamlessly as Alice submits Column 3.*

**Client 1 (`bh-Client1` — `Alice`) Abrupt Disconnect, Reconnect & Resumed Move:**

```text
>>> YOUR TURN! (Player 1 - 'X')
Enter column (1-7) or 'q' to quit: ^C
[CLIENT] Connection interrupted abruptly (Ctrl+C). Re-launch with '-n Alice' within grace period to resume.
[CLIENT] Socket closed. Disconnected.
bh-Client1:~/connect-four# python3 client.py -i server.hollis.edu -p 8080 -n Alice
============================================================
 Connect Four CLI Game Client
 Target Server: server.hollis.edu (192.168.20.100):8080
 Player Alias:  Alice
============================================================
[CLIENT] Connected to server at 192.168.20.100:8080.

############################################################
               SESSION RESUMED (STATE_RESUME)
############################################################
  Reconnected:     Player 1 ('Alice')
  Your Role:       Player 1 ('Alice', Token: 'X')
############################################################

=============================================
               CURRENT SCOREBOARD
=============================================
  Player 1 (X) Wins: 1
  Player 2 (O) Wins: 0
  Draws:             0
  Total Rounds:      1
=============================================


  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | O | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | O | X | . | . |
  +---+---+---+---+---+---+---+
    1   2   3   4   5   6   7  

>>> YOUR TURN! (Player 1 - 'X')
Enter column (1-7) or 'q' to quit: 3
[CLIENT] Submitting move for Column 3...

  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | O | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | X | O | X | . | . |
  +---+---+---+---+---+---+---+
    1   2   3   4   5   6   7  

[*] Waiting for Player 2 ('O') to make a move...
```

**Client 2 (`bh-Client2` — `Bob`) Opponent View During Disconnect & Resume:**

```text
[*] Waiting for Player 1 ('X') to make a move...

[SERVER NOTICE] Player 1 ('Alice') disconnected abruptly.
[*] Server is preserving game state for 60s while waiting for reconnection...

############################################################
               SESSION RESUMED (STATE_RESUME)
############################################################
  Reconnected:     Player 1 ('Alice')
  Your Role:       Player 2 ('Bob', Token: 'O')
############################################################

=============================================
               CURRENT SCOREBOARD
=============================================
  Player 1 (X) Wins: 1
  Player 2 (O) Wins: 0
  Draws:             0
  Total Rounds:      1
=============================================


  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | O | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | O | X | . | . |
  +---+---+---+---+---+---+---+
    1   2   3   4   5   6   7  

[*] Waiting for Player 1 ('X') to make a move...

  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | . | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | . | O | . | . | . |
  +---+---+---+---+---+---+---+
  | . | . | X | O | X | . | . |
  +---+---+---+---+---+---+---+
    1   2   3   4   5   6   7  

>>> YOUR TURN! (Player 2 - 'O')
Enter column (1-7) or 'q' to quit: 
```

---

## Part B: Architectural Choices & Project Retrospective

### 1. Architectural Model Selection (`selectors` vs. Multi-Threading)

For the Connect Four server (`server.py`), **single-threaded non-blocking I/O multiplexing** using Python's `selectors` module (`selectors.DefaultSelector`) was selected over a multi-threaded (`threading.Thread`) architecture.

| Evaluation Dimension | Non-Blocking `selectors` (Chosen) | Multi-Threading (`threading.Thread`) |
| :--- | :--- | :--- |
| **State Isolation & Synchronization** | All event callbacks run sequentially on a single thread; `board`, `active_player`, `match_scores`, `fsm_state`, and `client_sessions` are mutated atomically without mutex locks (`threading.Lock`) or inter-thread queues (`queue.Queue`). | Requires explicit mutex locks and/or thread-safe queues to guard shared board, score, and session dictionaries; misordered locks risk deadlocks or torn state during simultaneous disconnects. |
| **Resource Overhead & Context Switching** | Single OS thread with minimal memory footprint and zero OS thread context-switching overhead—ideal for lightweight CML Alpine Linux VM nodes. | Allocates separate thread stacks per client and introduces OS scheduler context-switching and Python GIL contention. |
| **Timers & Reconnection Grace Period** | `selector.select(timeout=0.5)` wakes deterministically every 500 ms to evaluate `TEMPORARILY_DISCONNECTED` elapsed time in `_check_reconnect_timeouts()` without extra watchdog threads. | Requires dedicated timer/watchdog threads (`threading.Timer`) synchronized back into shared game-state locks. |
| **Scalability & Trade-offs** | Scales cleanly to large numbers of idle/turn-based connections; the primary trade-off is that handlers must never block (solved via non-blocking sockets and per-session `write_buffer` + `EVENT_WRITE` backpressure). | Straightforward when wrapping blocking third-party calls, but adds unnecessary synchronization complexity for a turn-based JSON/TCP game server. |

---

### 2. Python Standard Library Choices & Rationale

The entire application uses **only the Python 3 standard library**, requiring zero third-party `pip` packages so `server.py` and `client.py` deploy cleanly onto minimal Alpine Linux nodes inside CML. *(Note: `threading` was intentionally omitted because `selectors` provides deterministic single-threaded concurrency without locks.)*

| Standard Library | Where Used | Rationale & Protocol Support |
| :--- | :--- | :--- |
| `socket` | `server.py`, `client.py`, `test_connect_four.py` | Provides TCP stream sockets (`AF_INET`, `SOCK_STREAM`), `SO_REUSEADDR`, non-blocking mode (`setblocking(False)`), and `socket.gethostbyname()` for IPv4 A-record DNS resolution of `server.hollis.edu` (avoiding Alpine `AAAA` lookup failures) with explicit `socket.gaierror` handling. |
| `selectors` | `server.py` | High-level OS I/O multiplexing (`DefaultSelector` wrapping `epoll` on Linux / `select` on Windows) to service the listening socket, pending `CONNECT` handshakes, active client reads (`EVENT_READ`), and backpressured writes (`EVENT_WRITE`) without blocking. |
| `json` | `server.py`, `client.py`, `test_connect_four.py` | Serializes and deserializes structured protocol messages (`CONNECT`, `LOBBY_WAIT`, `GAME_START`, `MOVE`, `STATE_UPDATE`, `PLAYER_DISCONNECTED`, `STATE_RESUME`, `GAME_OVER`, `ERROR`, `DISCONNECT`) paired with `\n` newline delimiters. |
| `argparse` | `server.py`, `client.py` | Enforces required CLI flags (`-i`, `-p`), optional `-n` alias and `-g` grace period, port bounds (`1024–65535`), and usage help (`-h`) via `CustomArgumentParser` without Python tracebacks. |
| `time` | `server.py`, `test_connect_four.py` | Uses `time.monotonic()` in `server.py` to measure disconnection duration against the 60-second grace period reliably regardless of system wall-clock drift. |
| `dataclasses` | `server.py` | Models `PendingSession` and `ClientSession` state containers cleanly (`sock`, `addr`, `player_id`, `alias`, `status`, `disconnected_at`, `buffer`, `write_buffer`). |
| `functools` | `server.py`, `client.py` | Wraps `print = functools.partial(print, flush=True)` so daemon/CLI output flushes immediately across serial consoles and pipes. |
| `sys` & `typing` | `server.py`, `client.py`, `test_connect_four.py` | Controls clean non-zero exit codes (`sys.exit(1)` on DNS/connection errors) and provides static type annotations for maintainability. |
| `subprocess` | `test_connect_four.py` | Launches live `server.py` and `client.py` subprocesses during automated verification of CLI flags, DNS errors, gameplay, reconnection, and grace-period timeouts. |

---

### 3. Project Retrospective

#### What Went Right
* **Protocol-First Blueprinting:** Defining explicit JSON schemas (`sprint_1_protocol.md`) and FSM transitions (`sprint_1_fsm.md`) before writing socket code kept `server.py` and `client.py` tightly aligned across Sprints 3–5.
* **Single-Threaded `selectors` Resilience:** Implementing turn enforcement, multi-round score persistence, non-blocking `write_buffer` flushing, and the 60-second `TEMPORARILY_DISCONNECTED` grace timer inside one `selectors` loop avoided concurrency bugs and allowed the server to survive 150 ms latency, 20 ms jitter, and 8% packet loss without stalling.
* **Cross-Platform & Alpine Compatibility:** Using `socket.gethostbyname()` for IPv4 A-record resolution and pure ASCII board rendering avoided Alpine Linux `AAAA` DNS errors and Windows `cp1252` encoding issues.

#### What Could Be Improved
* **Client Input Multiplexing:** In `client.py`, `input()` blocks while waiting for the active player's column choice; if the opponent disconnects *while* it is the local player's turn, `PLAYER_DISCONNECTED` / `STATE_RESUME` messages wait in the socket buffer until the user submits input. Multiplexing `sys.stdin` with `selectors` on POSIX (or using a lightweight input thread) would display opponent notices immediately regardless of turn state.
* **Cryptographic Session Tokens:** Reconnection currently matches returning sockets by player alias (`player_id`). Issuing a server-generated random session token alongside the alias would prevent another client from claiming a held slot by guessing a player's name.
* **Multi-Room Matchmaking:** The current server manages one 2-player match at a time; wrapping `client_sessions`, `board`, and `match_scores` inside a `GameRoom` dictionary keyed by `room_id` would enable multiple concurrent Connect Four matches on a single server instance.

---

### 4. Video Voiceover Walkthrough

* **Video Deliverable:** [`sprint_5_video_walkthrough.mp4`](./sprint_5_video_walkthrough.mp4) (`1920x1080` 1080p, `30 fps`, H.264 `yuv420p`, AAC stereo, `6:11` duration, `22.7 MB`, narrated in student's own voice)
* **Contents Covered:**
  * **Part 1 (Network Explanation & Wireshark Deep-Dive):** Walkthrough of the CML 1-router 3-subnet topology (`bh-R1`, `bh-Client1`, `bh-Client2`, `bh-Server`, `ext-conn`), symmetrical cross-subnet packet flow (`192.168.10.2` $\rightarrow$ `Gi0/1` $\rightarrow$ `bh-R1` $\rightarrow$ `Gi0/3` $\rightarrow$ `192.168.20.100`), R1 gateway/DHCP/DNS roles, `sprint_4_dns_lookup.pcap` (UDP 53 query/response), active CML Link Condition settings (`150 ms` latency, `20 ms` jitter, `8%` loss), and `sprint_5_degraded_network.pcap` (`CONNECT`/`MOVE`/`STATE_UPDATE`/`STATE_RESUME` JSON payloads, `tcp.analysis.retransmission`, `tcp.analysis.duplicate_ack`, and RTT/timeout delays).
  * **Part 2 (Live Gameplay & Stateful Reconnect Demo):** Launching `server.py` and two `client.py` instances resolving `server.hollis.edu`, input validation, alternating turns, Round 1 victory + live scoreboard update, abrupt `Ctrl+C` disconnect on `bh-Client1` mid-Round 2, server state preservation (`TEMPORARILY_DISCONNECTED`), and `STATE_RESUME` reconnection followed by resumed gameplay without state loss.
