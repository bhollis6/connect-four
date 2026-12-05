# Connect Four - Network CLI Game

**Course:** CS 457 - Computer Networks  
**Author:** Braden Hollis  
**Language:** Python 3.x (Standard Library only - zero external dependencies)  
**Target Environment:** Cisco Modeling Labs (CML) 1-Router Multi-Subnet Topology & Local Development  

---

## 1. Project Overview

This repository contains an authoritative, networked two-player **Connect Four** command-line game deployed across a 1-router, 3-subnet Cisco Modeling Labs (CML) topology (`server.hollis.edu`).

---

## 2. Key Features & Architecture

* **Transport & Framing:** TCP stream sockets (`AF_INET`, `SOCK_STREAM`) using newline-delimited (`\n`) UTF-8 JSON payloads with `bytearray` stream buffers to eliminate coalescing and fragmentation bugs.
* **Server Concurrency:** Single-threaded non-blocking I/O multiplexing via Python's `selectors.DefaultSelector()` with per-session non-blocking `write_buffer` (`EVENT_WRITE`) support for degraded/lossy links.
* **Stateful Disconnect & Reconnect Recovery (Sprint 5):**
  * Abrupt socket drops (`ConnectionResetError`, `BrokenPipeError`, `Ctrl+C`, or unexpected TCP EOF) place the player in `TEMPORARILY_DISCONNECTED` for a configurable grace period (default `60s`), preserving the board, scores, and active turn.
  * Reconnecting with the matching player alias (`-n <alias>` or interactive prompt) re-attaches the socket and broadcasts `STATE_RESUME` to restore gameplay seamlessly.
* **Authoritative Rules & DNS Handling:** Validates turn ownership, column bounds (1–7), column capacity, gravity drops, win/draw states, and catches `socket.gaierror` cleanly with router DNS diagnostics.

---

## 3. Running the Applications

### 3.1 Server Command (`server.py`)

```bash
# Display help instructions
python3 server.py -h

# Start server on port 4570 (binds to 0.0.0.0, 60s reconnect grace period)
python3 server.py -p 4570

# Optional: specify a custom reconnect grace period in seconds
python3 server.py -p 4570 -g 60
```

**Options:**
* `-h`, `--help`: Displays help usage syntax.
* `-p`, `--port`: Listening port number (required, valid range: `1024-65535`).
* `-g`, `--grace-period`: Reconnection grace period in seconds (optional, default: `60`).

---

### 3.2 Client Command (`client.py`)

```bash
# Display help instructions
python3 client.py -h

# Connect to authoritative DNS server hostname in CML
python3 client.py -i server.hollis.edu -p 4570

# Optional: pass player alias directly (also prompted if omitted)
python3 client.py -i server.hollis.edu -p 4570 -n Alice
```

**Options:**
* `-h`, `--help`: Displays help usage syntax.
* `-i`, `--hostname`: Server DNS hostname or IP address (required).
* `-p`, `--port`: Server port number (required, valid range: `1024-65535`).
* `-n`, `--name`: Player alias/ID used to join or reconnect to an active match (optional; prompts interactively if omitted).

---

## 4. Running the Automated Test Suite

```bash
python3 test_connect_four.py
```

---

## 5. Repository Structure

```text
├── client.py                     # Interactive Connect Four CLI client (with STATE_RESUME & DNS handling)
├── server.py                     # Authoritative non-blocking game server (selectors + stateful reconnect)
├── test_connect_four.py          # Automated verification suite (Sprint 3 & Sprint 5 tests)
├── README.md                     # Project documentation & run guide
├── sprint_0_sow.md               # Sprint 0: Statement of Work (standardized deliverable)
├── sprint_1_protocol.md          # Sprint 1: Application Protocol Blueprint (updated with STATE_RESUME)
├── sprint_1_fsm.md               # Sprint 1: Game Finite State Machine (Mermaid)
├── sprint_2_concurrency.md       # Sprint 2: Non-blocking selectors architecture & sequence diagram
├── sprint_4_topology.yaml        # Sprint 4: Exported CML 1-router topology
├── sprint_4_dns_lookup.pcap      # Sprint 4: Wireshark DNS lookup trace
├── sprint_4_network_report.pdf   # Sprint 4: Network verification report
├── sprint_5_degraded_network.pcap # Sprint 5: Wireshark trace under CML link impairments
├── sprint_5_report.md            # Sprint 5: Combined Impairment, Reconnection & Architectural Report
├── sprint_5_video_walkthrough.mp4 # Sprint 5: 1080p MP4 voiceover walkthrough
├── images/                       # Sprint 5: CML & Wireshark annotated verification screenshots
├── execution_log.md              # Sprint 3: Multi-turn interactive gameplay execution log
├── execution_log.txt             # Sprint 3: Raw console output capture
├── ai_prompts.md                 # Documented constrained AI prompts
└── how_ai_was_used.md            # AI tool usage disclosure
```
