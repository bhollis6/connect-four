# Game Finite State Machine (FSM) Specification

```mermaid
stateDiagram-v2
    [*] --> INIT
    INIT --> WAITING_FOR_PLAYERS : Server Started & Listening
    WAITING_FOR_PLAYERS --> GAME_START : 2 Clients Connected (CONNECT)
    GAME_START --> PLAYER_TURN : Initialize Board & Assign Roles

    PLAYER_TURN --> EVALUATE_MOVE : Active Player Sends MOVE
    PLAYER_TURN --> PLAYER_TURN : Out-of-turn MOVE / Invalid Payload (Send ERROR)
    PLAYER_TURN --> GAME_OVER : Intentional DISCONNECT (Winner by Forfeit)
    PLAYER_TURN --> WAITING_FOR_RECONNECT : Abrupt Drop (Mark TEMPORARILY_DISCONNECTED)

    WAITING_FOR_RECONNECT --> PLAYER_TURN : Returning Alias Reconnects <= 60s (Send STATE_RESUME)
    WAITING_FOR_RECONNECT --> WAITING_FOR_RECONNECT : MOVE Attempted While Paused (Send ERROR)
    WAITING_FOR_RECONNECT --> GAME_OVER : Grace Period Expired / Intentional Quit (Forfeit)

    EVALUATE_MOVE --> PLAYER_TURN : Valid Move (Next Player Turn)
    EVALUATE_MOVE --> PLAYER_TURN : Invalid Move - Column Full (Send ERROR)
    EVALUATE_MOVE --> GAME_OVER : Victory or Draw Detected

    GAME_OVER --> CLEANUP : Broadcast Final Results & Scores
    CLEANUP --> PLAYER_TURN : Both Connected -> Start Next Round
    CLEANUP --> WAITING_FOR_PLAYERS : Reset State for New Match
```
