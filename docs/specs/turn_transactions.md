# Turn transactions

Status: implemented ([#276](https://github.com/jschm42/taleweaver/issues/276)).

SQLite allows one writer at a time. A turn used to save the player message, wait for all its model calls and commit at the end, which blocked every other write on the server for that time. Now a turn is committed in steps.

## Rule

No write transaction is open while a turn waits for a model or an image. Code that is about to wait calls `release_turn_lock(manager)`, or `release_write_lock(db, state)` where the turn manager is not known (`backend/engine/turn/turn_transaction.py`). Both commit only when something was written.

| Commit | Contains |
| --- | --- |
| Before Pass 1 | Player message, open-turn marker |
| Before a rule check that asks a model | Only what already took effect, e.g. a soft rule's script. Dice rolls and violations wait in memory. |
| Before Pass 2 | The complete outcome and the prompt of the narration |
| After Pass 2 | Narration, scripts after it, clock tick; the marker is removed |
| Afterwards | Images of a new room, compressed history, checkpoints |

The same rule holds for combat events, banter and aftermath, prompt suggestions, choice dialogs, the epilogue, the Play-Agent's decisions, dynamic scenes and the adventure generator.

After a long wait the turn reads session state and avatar again (`reload_after_wait`), so a cut-scene confirmed or a setting changed meanwhile is kept.

## When a turn breaks off

`entity_states["__open_turn__"]` (`open_turn.py`) holds the message, the phase and what is needed to go on. It covers model errors, a lost connection and a restarted server.

| Phase | Meaning | Same message again (retry) | Another message |
| --- | --- | --- | --- |
| `received` | Nothing judged yet | The turn runs in full; the message is not saved twice | The unanswered message is taken back |
| `applying` | Parts of the outcome are saved | Only narrated; the message is not judged again | The saved parts stay |
| `narrating` | The outcome is complete | Only narrated, from the stored prompt | The outcome stays, without a narration |

- A retry is accepted while a choice dialog is open, because the dialog may come from the turn that broke off.
- What happened before the first model call, such as a talent's cost or a walk through an exit, is not repeated by a retry.
- A failed narration after `/rest <duration>` is no error: the time has passed, and the same command is a new rest.
- In a fight every action is saved where the round stands. A fight that broke off continues with the next actor.
- Checkpoints and saves never contain the marker.

## Limits

- `tw.llm.ask` runs inside a script and answers synchronously. The lock can stay open during that call.
- Two turns of the same session at the same time are not kept apart; that is the scene lease of [multiplayer.md](multiplayer.md).
