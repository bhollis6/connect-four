# How AI Was Used in This Project (Sprints 0–5)

## Sprints 0, 1 & 2: Architectural Design & Verification
* **Markdown & Diagram Generation:** AI assistants helped draft initial boilerplate Markdown documents and Mermaid `stateDiagram-v2` / `sequenceDiagram` syntax aligned with each assignment rubric.
* **Rubric Verification:** AI assisted in auditing message schemas, newline framing rules, TCP 0-byte EOF detection, and exception handling against course requirements.

## Sprint 3: Socket Implementation & Automated Testing
* **Constrained Code Drafting:** Prompted AI assistants using strict protocol and architecture constraints (documented in `ai_prompts.md`) to implement the single-threaded `selectors` server (`server.py`) and interactive CLI client (`client.py`).
* **DNS Resolution Error Handling:** Implemented the mandatory `try...except socket.gaierror` router diagnostic pattern and `argparse` port validation routing.
* **Automated Test Harness & Logs:** Created `test_connect_four.py` and captured multi-turn console execution transcripts (`execution_log.md` and `execution_log.txt`).
* **Debugging & Refinement:** Caught and resolved Windows `cp1252` Unicode encoding crashes by replacing emojis with ASCII indicators and added unbuffered output (`flush=True`).

## Sprint 4: CML 1-Router Topology, DHCP, DNS & Network Verification
* **Cisco IOSv & Alpine Linux Configuration:** Used AI guidance to verify the `bh-R1` interface addressing (`192.168.10.1/24`, `192.168.11.1/24`, `192.168.20.1/24`), multi-subnet DHCP pools (`CLIENT1_POOL`, `CLIENT2_POOL`) with excluded gateway addresses, authoritative DNS (`ip dns server`, `ip host server.hollis.edu 192.168.20.100`), NAT overload (PAT) out `Gi0/0`, and Alpine `udhcpc` / `ping -4` / `nslookup -type=A` commands.
* **Troubleshooting & Report Assembly:** Used AI to troubleshoot Alpine Linux IPv6 (`AAAA`) DNS lookup behavior against Cisco IOS DNS and to organize CLI verification outputs and Wireshark trace explanations (`sprint_4_dns_lookup.pcap`) inside `sprint_4_network_report.pdf`.

## Sprint 5: Impairment Resilience, Stateful Reconnection & Final Package
* **Stateful Reconnection Architecture:** Used AI to design and implement `PendingSession`, `TEMPORARILY_DISCONNECTED` 60-second grace-period tracking, `-n` player alias matching, `PLAYER_DISCONNECTED` / `STATE_RESUME` messaging, and `Ctrl+C` vs. `'q'` disconnect separation.
* **Impairment Hardening & Edge-Case Fixes:** Added `selectors.EVENT_WRITE` non-blocking write buffering in `server.py` for lossy/high-latency links and `awaiting_move_ack` in `client.py` to prevent stale prompts during concurrent `STATE_RESUME` + `STATE_UPDATE` delivery.
* **End-to-End Testing & Final Documentation:** Expanded `test_connect_four.py` to verify stateful reconnection and grace-period timeouts, standardized Deliverable #6 filenames (`sprint_0_sow.md`, `sprint_1_protocol.md`, `sprint_1_fsm.md`, `sprint_2_concurrency.md`), and drafted `sprint_5_report.md` (with Part A ready for live CML impairment screenshots, PCAP captures, and personal voiceover walkthrough).

All AI-assisted code, configurations, and documents were manually reviewed, executed, and verified against course requirements.
