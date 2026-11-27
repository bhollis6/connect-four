# Final Application Protocol Specification (Sprint 1 + Sprint 5 Reconnection)

## 1. Transport Layer & Packet Framing Mechanism

**Transport Protocol:** TCP (`socket.AF_INET`, `socket.SOCK_STREAM`)  
**Serialization Format:** Structured JSON (UTF-8)  
**Framing Mechanism:** Newline-Delimited `\n` (`0x0A`)  

### 1.1 Framing Rule Definition
Every JSON message is UTF-8 encoded and terminated by a single newline character `\n`. This solves TCP stream boundary coalescing and fragmentation on the wire.

### 1.2 Wire Stream Examples

```text
{"message_type": "CONNECT", "player_id": "Alice"}\n{"message_type": "MOVE", "column_number": 3}\n
```

### 1.3 Receiver Extraction Logic
Incoming bytes from `recv()` are appended to a per-socket `bytearray` buffer. While `\n` is present in the buffer, the receiver extracts the slice before `\n`, deletes the frame and `\n` from the buffer, decodes UTF-8, and parses JSON. Any partial trailing bytes remain buffered until the next `recv()` chunk completes the line.

---

## 2. Application Message Types

### 2.1 `CONNECT`
* **Direction:** Client $\rightarrow$ Server
* **Purpose:** Client requests to join a game room or reconnect to a held session using their alias.
* **Schema / Data Types:**
  * `message_type` (string): `"CONNECT"`
  * `player_id` (string, optional): Player alias/ID used for lobby identification and stateful reconnection
* **Sample Payload:**
  ```json
  {
    "message_type": "CONNECT",
    "player_id": "Alice"
  }
  ```

### 2.2 `LOBBY_WAIT`
* **Direction:** Server $\rightarrow$ Client
* **Purpose:** Server notifies the first connected client that it is waiting for Player 2.
* **Schema / Data Types:**
  * `message_type` (string): `"LOBBY_WAIT"`
* **Sample Payload:**
  ```json
  {
    "message_type": "LOBBY_WAIT"
  }
  ```

### 2.3 `GAME_START`
* **Direction:** Server $\rightarrow$ Clients
* **Purpose:** Server notifies both clients the game has started and assigns player numbers.
* **Schema / Data Types:**
  * `message_type` (string): `"GAME_START"`
  * `player_number` (int): `1` or `2`
  * `player_id` (string): Assigned player alias
* **Sample Payload:**
  ```json
  {
    "message_type": "GAME_START",
    "player_number": 1,
    "player_id": "Alice"
  }
  ```

### 2.4 `MOVE`
* **Direction:** Client $\rightarrow$ Server
* **Purpose:** Active player submits a column choice for Connect Four.
* **Schema / Data Types:**
  * `message_type` (string): `"MOVE"`
  * `column_number` (int): `1` to `7`
* **Sample Payload:**
  ```json
  {
    "message_type": "MOVE",
    "column_number": 6
  }
  ```

### 2.5 `STATE_UPDATE`
* **Direction:** Server $\rightarrow$ Clients
* **Purpose:** Server broadcasts updated board state and active player turn.
* **Schema / Data Types:**
  * `message_type` (string): `"STATE_UPDATE"`
  * `board` (list of lists): `6x7` matrix (`0` = empty, `1` = Player 1, `2` = Player 2)
  * `active_player` (int): `1` or `2`
* **Sample Payload:**
  ```json
  {
    "message_type": "STATE_UPDATE",
    "board": [[0, 0, 0, 0, 0, 0, 0], [0, 0, 0, 0, 0, 0, 0], [0, 0, 0, 0, 2, 2, 0], [0, 0, 0, 0, 1, 1, 0], [0, 0, 0, 0, 2, 2, 0], [0, 0, 0, 0, 1, 1, 0]],
    "active_player": 1
  }
  ```

### 2.6 `PLAYER_DISCONNECTED` (Sprint 5 Reconnect Notice)
* **Direction:** Server $\rightarrow$ Connected Opponent
* **Purpose:** Informs the remaining connected client that their opponent dropped abruptly and the server is preserving game state during the reconnection grace period.
* **Schema / Data Types:**
  * `message_type` (string): `"PLAYER_DISCONNECTED"`
  * `player_number` (int): `1` or `2`
  * `player_id` (string): Alias of the disconnected player
  * `grace_period` (int): Seconds remaining in the grace period (default `60`)
* **Sample Payload:**
  ```json
  {
    "message_type": "PLAYER_DISCONNECTED",
    "player_number": 1,
    "player_id": "Alice",
    "grace_period": 60
  }
  ```

### 2.7 `STATE_RESUME` (Sprint 5 Reconnection Handshake)
* **Direction:** Server $\rightarrow$ Clients
* **Purpose:** Sent to the returning player (and connected opponent) when a `TEMPORARILY_DISCONNECTED` player reconnects with matching `player_id`, restoring the board, scores, role, and active turn.
* **Schema / Data Types:**
  * `message_type` (string): `"STATE_RESUME"`
  * `player_number` (int): Recipient's player number (`1` or `2`)
  * `reconnected_player` (int): Reconnecting player's number (`1` or `2`)
  * `player_id` (string): Alias of the reconnecting player
  * `board` (list of lists): Preserved `6x7` grid
  * `active_player` (int): Preserved turn (`1` or `2`)
  * `scores` (dict): Preserved scoreboard (`player_1_wins`, `player_2_wins`, `draws`, `rounds_played`)
* **Sample Payload:**
  ```json
  {
    "message_type": "STATE_RESUME",
    "player_number": 1,
    "reconnected_player": 1,
    "player_id": "Alice",
    "board": [[0, 0, 0, 0, 0, 0, 0], [0, 0, 0, 0, 0, 0, 0], [0, 0, 0, 0, 0, 0, 0], [0, 0, 0, 0, 0, 0, 0], [0, 0, 0, 2, 0, 0, 0], [0, 0, 1, 1, 0, 0, 0]],
    "active_player": 2,
    "scores": {
      "player_1_wins": 0,
      "player_2_wins": 0,
      "draws": 0,
      "rounds_played": 0
    }
  }
  ```

### 2.8 `ERROR`
* **Direction:** Server $\rightarrow$ Client
* **Purpose:** Server notifies a client of an out-of-turn move, full column, paused state, or invalid payload.
* **Schema / Data Types:**
  * `message_type` (string): `"ERROR"`
  * `error_message` (string): Describes the error
* **Sample Payload:**
  ```json
  {
    "message_type": "ERROR",
    "error_message": "Your move's selected column is full."
  }
  ```

### 2.9 `DISCONNECT`
* **Direction:** Client $\rightarrow$ Server
* **Purpose:** Client notifies server of an intentional exit/resignation (`q` command).
* **Schema / Data Types:**
  * `message_type` (string): `"DISCONNECT"`
* **Sample Payload:**
  ```json
  {
    "message_type": "DISCONNECT"
  }
  ```

### 2.10 `GAME_OVER`
* **Direction:** Server $\rightarrow$ Clients
* **Purpose:** Server broadcasts final game outcome (Win, Draw, Forfeit) and match scores.
* **Schema / Data Types:**
  * `message_type` (string): `"GAME_OVER"`
  * `final_game_outcome` (int): `0` (draw), `1` (Player 1 wins), `2` (Player 2 wins)
  * `scores` (dict): Cumulative scoreboard (`player_1_wins`, `player_2_wins`, `draws`, `rounds_played`)
* **Sample Payload:**
  ```json
  {
    "message_type": "GAME_OVER",
    "final_game_outcome": 1,
    "scores": {
      "player_1_wins": 1,
      "player_2_wins": 0,
      "draws": 0,
      "rounds_played": 1
    }
  }
  ```

---

## 3. Connection Termination & Stateful Reconnection Lifecycle

### 3.1 Intentional Application Disconnection (`DISCONNECT`)
When a user intentionally quits (`q`), the client sends `DISCONNECT`. The server immediately awards victory by forfeit (`GAME_OVER`) to the opponent, closes both sockets cleanly, and transitions to `WAITING_FOR_PLAYERS`.

### 3.2 Abrupt Disconnection & Grace-Period State Preservation
When a socket drops abruptly (`ConnectionResetError`, `BrokenPipeError`, `OSError`, or unexpected TCP 0-byte `EOF` without `DISCONNECT`) during an active game:
1. The server closes the dropped socket without deleting the room.
2. The player's `ClientSession` is marked `TEMPORARILY_DISCONNECTED` with a timestamp.
3. Board, scores, and `active_player` are preserved for the configured grace period (`60s` default).
4. If the returning player reconnects with their matching `player_id` alias before expiration, the server re-attaches their new socket and broadcasts `STATE_RESUME`.
5. If the grace period expires, the connected opponent wins by forfeit (`GAME_OVER`).
