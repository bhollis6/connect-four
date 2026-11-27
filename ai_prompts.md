# AI Prompting & Constraint Strategy (CS 457 — Sprints 0–5)

This document records the system prompts and constraint strategies used with AI coding assistants (ChatGPT, Claude, GitHub Copilot, and Antigravity) across **Sprints 0 through 5** of the Connect Four networked game project.

---

## 1. Constraint Philosophy & AI Policy Compliance

In accordance with course guidelines, AI coding assistants were **strictly constrained** to prevent generic, unvalidated boilerplate. Every generation task was bounded by:
1. **The Custom Wire Protocol:** Forcing newline-delimited (`\n`) UTF-8 JSON payloads matching `protocol_blueprint.md` / `sprint_1_protocol.md`.
2. **Deterministic Stream Framing:** Prohibiting assumptions that `sock.recv()` returns discrete messages; requiring dedicated `bytearray` stream buffers.
3. **The Finite State Machine (FSM):** Enforcing explicit states (`INIT`, `WAITING_FOR_PLAYERS`, `GAME_START`, `PLAYER_TURN`, `EVALUATE_MOVE`, `WAITING_FOR_RECONNECT`, `GAME_OVER`, `CLEANUP`).
4. **The Concurrency Architecture:** Enforcing single-threaded non-blocking I/O multiplexing via `selectors` (`sprint_2_concurrency.md`).
5. **Network & Topology Accuracy:** Constraining Cisco IOSv CLI commands, Alpine Linux commands, and DNS/NAT behavior to match the exact 1-router, 3-subnet CML topology (`sprint_4_topology.yaml`).
6. **Robust Error & Link-Impairment Handling:** Enforcing TCP 0-byte EOF detection, `socket.gaierror` handling, non-blocking `EVENT_WRITE` buffering, and 60-second stateful reconnection recovery.

---

## 2. Documented System Prompts by Sprint

### Sprint 0–2: Planning, Protocol Blueprint & Concurrency Design

#### Prompt 1: Newline-Delimited Frame Serialization (Sprint 1)
> "Write a modular Python function `send_framed_message(sock: socket.socket, message: dict) -> bool` that serializes a dictionary to JSON, appends a `\n` newline delimiter character (0x0A), encodes the payload into UTF-8 bytes, and transmits it across a TCP stream socket using `sendall()`. Do NOT use generic or unconstrained socket code. Trap `ConnectionResetError`, `BrokenPipeError`, and `OSError` to return `False` rather than crashing."

#### Prompt 2: Stream Buffer Extraction & Message Delineation (Sprint 1)
> "Write a Python function `extract_messages_from_buffer(buffer: bytearray) -> list[dict]` to extract application messages from a continuous TCP byte-stream. The function must scan the `bytearray` buffer for `\n` delimiters. For every `\n` found, extract the bytes before the delimiter, delete the frame and delimiter from the buffer, decode the frame as UTF-8, and parse it using `json.loads()`. Any partial trailing bytes must remain in the buffer for future `recv()` chunks. In the socket read loop, explicitly check `if not chunk:` to detect TCP 0-byte EOF and avoid infinite CPU loops."

#### Prompt 3: Mermaid FSM & Sequence Diagrams (Sprint 1 & 2)
> "Generate valid GitHub-renderable Mermaid `stateDiagram-v2` and `sequenceDiagram` specifications modeling our Connect Four protocol (`CONNECT`, `LOBBY_WAIT`, `GAME_START`, `MOVE`, `STATE_UPDATE`, `ERROR`, `DISCONNECT`, `GAME_OVER`), single-threaded `selectors` event loop isolation, out-of-turn/full-column error paths, and abrupt disconnect handling."

---

### Sprint 3: Socket Implementation & Automated Testing

#### Prompt 4: Server Concurrency & FSM Game Engine (`server.py`)
> "Implement an authoritative Connect Four game server in Python 3 (`server.py`) using non-blocking I/O multiplexing with the standard library `selectors` module (`selectors.DefaultSelector()`).
> Constraints:
> - Parse CLI arguments `-h` (help) and `-p <port>` (required, validating integer range 1024-65535). Bind the listening socket to `0.0.0.0`.
> - Do not use threads, locks, or external third-party libraries. Run sequentially on a single-threaded selector loop.
> - Maintain client sessions in a dictionary mapping `player_id` (1 and 2) to dedicated `ClientSession` objects containing socket descriptor, address, and dedicated `bytearray` buffer.
> - Enforce the 2-player capacity and authoritative Connect Four rules (active turn, column bounds 1–7, column capacity `board[0][col-1] == 0`, gravity drop, horizontal/vertical/diagonal win and draw checks).
> - Broadcast `STATE_UPDATE` and `GAME_OVER` (with persistent `match_scores`) cleanly."

#### Prompt 5: Client Application & Graceful DNS Resolution (`client.py`)
> "Implement a Connect Four CLI game client (`client.py`) in Python 3.
> Constraints:
> - Parse CLI arguments `-h` (help), `-i <server_hostname_or_ip>` (required), and `-p <port>` (required, validating range 1024-65535).
> - Mandatory DNS Error Handling: Resolve the hostname using `socket.gethostbyname()`. Catch `socket.gaierror` explicitly; if caught, print `[ERROR] Unable to resolve DNS hostname '<hostname>'. Please check your Cisco router DNS configuration ('ip dns server' / 'ip host') or verify domain spelling.` and exit cleanly with status code `1`. Do NOT print raw tracebacks.
> - Render a clean ASCII 6x7 grid (`.` for empty, `X` for Player 1, `O` for Player 2), clear turn status, and scoreboard summaries."

#### Prompt 6: Automated Verification Test Suite (`test_connect_four.py`)
> "Write a standard-library automated test suite (`test_connect_four.py`) verifying CLI help flags, missing/out-of-range port rejections without tracebacks, `socket.gaierror` handling, live 2-client `LOBBY_WAIT` / `GAME_START` / `STATE_UPDATE` exchanges, out-of-turn `ERROR` responses, gravity drops, and disconnect handling."

---

### Sprint 4: CML 1-Router Network Topology, DHCP, DNS & Verification

*(Reconstructed prompts reflecting the AI-assisted Sprint 4 infrastructure configuration and report assembly)*

#### Prompt 7: Cisco IOSv Router R1 Multi-Subnet, DHCP, DNS & NAT Configuration
> "Provide the exact Cisco IOSv configuration commands for router `bh-R1` in CML to interconnect three routed subnets (`Gi0/1`: `192.168.10.1/24` for `bh-Client1`, `Gi0/2`: `192.168.11.1/24` for `bh-Client2`, `Gi0/3`: `192.168.20.1/24` for `bh-Server`) with `ip routing`.
> Constraints:
> - Configure `ip dhcp excluded-address` for `.1` gateways and separate DHCP pools `CLIENT1_POOL` and `CLIENT2_POOL` distributing default-router and DNS pointing to `192.168.10.1` and `192.168.11.1`.
> - Enable `ip domain lookup` and `ip dns server` with static host mapping `ip host server.hollis.edu 192.168.20.100`.
> - Configure `Gi0/0` connected to `ext-conn` (NAT mode) via `ip address dhcp` and `ip nat outside`, mark `Gi0/1–Gi0/3` as `ip nat inside`, and configure NAT overload (PAT) with `access-list 1` for all three internal `/24` subnets without adding a static `8.8.8.8` upstream name-server."

#### Prompt 8: Alpine Linux Node Networking & DNS/ICMP Verification
> "Give the Alpine Linux CLI commands for `bh-Server`, `bh-Client1`, and `bh-Client2` in CML to:
> - Configure `bh-Server` with static IP `192.168.20.100/24`, default gateway `192.168.20.1`, and `/etc/resolv.conf` pointing to `192.168.20.1`.
> - Acquire dynamic DHCP leases on `bh-Client1` and `bh-Client2` using `udhcpc -i eth0` and verify `ip addr`, `ip route`, and `/etc/resolv.conf`.
> - Verify cross-subnet reachability and IPv4 A-record DNS resolution using `ping -4` and `nslookup -type=A server.hollis.edu` (avoiding Alpine AAAA lookup failures), and install `git` / `python3` with `sync` so packages persist."

#### Prompt 9: Sprint 4 Verification Report & Wireshark Analysis (`sprint_4_network_report.pdf`)
> "Structure a Sprint 4 Network Verification Report covering our exported `sprint_4_topology.yaml` (`bh-Client1`, `bh-Client2`, `bh-Server`, `bh-R1`, `ext-conn`), router verification commands (`show ip interface brief`, `show ip route`, `show ip dhcp binding`, `show hosts`), client `ping`/`nslookup` outputs, and annotated analysis of `sprint_4_dns_lookup.pcap` (UDP port 53 DNS Standard Query and Response returning `192.168.20.100`)."

---

### Sprint 5: Link Degradation Resilience, Stateful Reconnection & Final Package

#### Prompt 10: Stateful Disconnect/Reconnect & Non-Blocking Write Buffering
> "Update `server.py` and `client.py` to satisfy Sprint 5's stateful disconnect/reconnect recovery and CML link-impairment resilience without breaking Sprint 1–4 behavior.
> Constraints:
> - Introduce `PendingSession` so incoming TCP connections wait for `CONNECT` (with `player_id` alias) before slot assignment or rejection.
> - On abrupt socket drops (`ConnectionResetError`, `BrokenPipeError`, unexpected TCP EOF, or `Ctrl+C` on client), mark the session `TEMPORARILY_DISCONNECTED`, move FSM to `WAITING_FOR_RECONNECT`, notify the opponent via `PLAYER_DISCONNECTED`, and hold `board`, `match_scores`, and `active_player` for a configurable grace period (default `60s`, `-g` flag).
> - Keep `'q'` sending explicit `DISCONNECT` for immediate intentional forfeit.
> - When the returning player reconnects with matching alias (`-n` flag or interactive prompt), re-attach the new socket and broadcast `STATE_RESUME` to both clients; expire unreturned sessions cleanly in the `selectors` loop.
> - Replace direct `sendall()` on non-blocking server sockets with per-session `write_buffer` + `selectors.EVENT_WRITE` handling for `BlockingIOError` under 5–10% packet loss and 100–250ms latency, and guard client `awaiting_move_ack` so queued `STATE_RESUME` frames never trigger stale prompts."

#### Prompt 11: Sprint 5 Test Coverage & Final Deliverable Package
> "Extend `test_connect_four.py` with automated tests for stateful reconnection (multi-round score preservation, abrupt drop, move pause enforcement, wrong-alias intruder rejection, `STATE_RESUME`, and grace-period timeout expiration). Also generate the Sprint 5 standardized documentation package (`sprint_0_sow.md`, `sprint_1_protocol.md`, `sprint_1_fsm.md`, `sprint_2_concurrency.md`, updated `README.md`, and `sprint_5_report.md`)."

---

## 3. Human Verification & Iteration

Every artifact produced using these constrained prompts was manually audited and tested:
* **Wire Protocol Compliance:** Confirmed exact JSON key names (`message_type`, `player_id`, `column_number`, `active_player`, `final_game_outcome`, `scores`, `grace_period`).
* **Cross-Platform & Alpine Compatibility:** Replaced Unicode emojis with ASCII banners to prevent Windows `cp1252` errors and relied on `socket.gethostbyname()` for IPv4 A-record lookups on Alpine Linux.
* **Live Subprocess & Edge-Case Debugging:** Caught and fixed `argparse` port validation tracebacks, non-blocking `BlockingIOError` risk, `Ctrl+C` vs. `'q'` disconnect semantics, and stale-prompt race conditions on `STATE_RESUME`.
