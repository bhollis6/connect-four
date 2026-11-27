# CS 457 Project Statement of Work (SOW) & Protocol Specification

**Student Name:** Braden Hollis  
**Date:** 2026-09-17  
**Course:** CS 457 - Computer Networks  
**Target Server Domain:** `server.hollis.edu`

---

## 1. Game Selection & Scope (Sprint 0)

### 1.1 Game Overview

- **Chosen Game:** Connect Four
- **Player Capacity:** 2 Players (Simulated via 2 CML Client nodes)
- **Game Summary:** Connect Four is a turn-based game where players take turns dropping their assigned chips (`X` or `O`) into a 7-column by 6-row grid. The grid is suspended vertically so the chip falls down to the lowest available spot.

### 1.2 Core Game Rules & Win/Draw Conditions

- **Turn Mechanics:** The server assigns roles (Player 1 and Player 2). Player 1 goes first and alternates turns with Player 2. During a player's turn, a player inputs a column number (1-7) to drop their chip. Invalid moves (inputting a column that is full or out of bounds) are rejected.
- **Victory Condition:** A player wins the game if four of their own chips are connected horizontally, vertically, or diagonally.
- **Draw/Tie Condition:** A tie happens if the entire grid is filled without either player connecting four of their own chips horizontally, vertically, or diagonally.

---

## 2. Application-Layer Messaging Protocol Blueprint (Sprint 1 Deliverable)

### 2.1 Message Transport & Serialization Format

- **Transport Protocol:** TCP
- **Serialization Format:** Structured JSON (UTF-8)
- **Framing Mechanism:** Newline-delimited (`\n`) JSON payloads

### 2.2 Message Schema Summary

1. `CONNECT` (Client -> Server): Request to join or reconnect to the game room with player alias (`player_id`).
2. `LOBBY_WAIT` (Server -> Client): Notification that server is waiting for Player 2.
3. `GAME_START` (Server -> Clients): Game initiated, assigns roles (`player_number`: 1 or 2).
4. `MOVE` (Client -> Server): Player action (`column_number`: 1-7).
5. `STATE_UPDATE` (Server -> Clients): Broadcast current 6x7 game board and `active_player`.
6. `PLAYER_DISCONNECTED` (Server -> Client): Notification that opponent abruptly dropped and state is preserved for the grace period.
7. `STATE_RESUME` (Server -> Clients): Restores board, scores, role, and active turn upon reconnection.
8. `GAME_OVER` (Server -> Clients): Victory / Draw / Forfeit notification with final scores.
9. `ERROR` (Server -> Client): Out-of-turn, invalid move, or malformed packet error.
10. `DISCONNECT` (Client -> Server): Intentional departure / resignation.

---

### 2.3 Game State Machine (FSM) Design

- **State Transitions:** `INIT` -> `WAITING_FOR_PLAYERS` -> `GAME_START` -> `PLAYER_TURN` <-> `EVALUATE_MOVE` -> (`WAITING_FOR_RECONNECT`) -> `GAME_OVER` -> `CLEANUP`.

---

## 3. Game Behavior & Server Concurrency Architecture (Sprint 2 Deliverable)

- **Architecture Choice:** Single-threaded Non-Blocking I/O Multiplexing (`selectors`) with per-session read/write buffers.
- **Turn & Score Synchronization:** Server validates active player ID, simulates gravity, checks win/draw conditions, updates `match_scores`, and broadcasts updates to all connected clients.

---

## 4. Coding & AI Implementation Plan (Sprint 3)

- **Permitted AI Tools:** GitHub Copilot, ChatGPT, Claude / Gemini coding assistants constrained by `ai_prompts.md`.
- **Constraint Strategy:** Force generated socket code to adhere strictly to the newline-delimited JSON schemas, `selectors` concurrency model, and FSM transitions designed in Sprints 1 & 2.

---

## 5. CML 1-Router Multi-Subnet Topology & Wireshark Plan (Sprint 4 & 5)

### 5.1 Subnet & Router Design

- **Subnet A (Client 1 - `bh-Client1`):** `192.168.10.0/24` (Interface `Gi0/1` on Router `bh-R1`, gateway `192.168.10.1`)
- **Subnet B (Client 2 - `bh-Client2`):** `192.168.11.0/24` (Interface `Gi0/2` on Router `bh-R1`, gateway `192.168.11.1`)
- **Subnet C (Game Server - `bh-Server`):** `192.168.20.0/24` (Interface `Gi0/3` on Router `bh-R1`, gateway `192.168.20.1`, static IP `192.168.20.100`)
- **External Connector (`ext-conn`):** Connected to `Gi0/0` on `bh-R1` with NAT overload (PAT)

### 5.2 DHCP Pools & DNS Configuration

- **Router `bh-R1` DHCP Pool 1 (`CLIENT1_POOL`):** `192.168.10.0/24`, default-router `192.168.10.1`, DNS `192.168.10.1`
- **Router `bh-R1` DHCP Pool 2 (`CLIENT2_POOL`):** `192.168.11.0/24`, default-router `192.168.11.1`, DNS `192.168.11.1`
- **Router `bh-R1` Authoritative DNS:** `ip dns server` and `ip host server.hollis.edu 192.168.20.100`
