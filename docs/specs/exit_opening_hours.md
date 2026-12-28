# Opening Hours of Exits

Status: implemented (issue #195).

A closed shop is not a locked puzzle door. An exit can have opening hours, or be passable only
while a certain character is there. Closing and opening is computed from the clock and the
character's position; nothing is stored and the lock is never touched.

Authoring syntax: [world-builder-syntax.md](../world-builder-syntax.md#opening-hours).
Scripting API: [scripting_engine.md](../scripting_engine.md#twexits).

## Decisions

| Question | Decision |
| --- | --- |
| Which direction? | From `from_scene_id` to `to_scene_id` only. The way back is always free, so nobody is trapped in a closed shop. |
| Locked and closed? | Both must be passed. A carried `item_to_unlock` opens a closed exit at any hour. |
| Where must the character be? | In either scene of the exit (a shopkeeper inside, a gate guard outside), visible and not defeated. |
| No clock, or a time system that counts units? | The hours do nothing (validator warning); `requires_npc_present` still works. World generation switches the clock on for exits with hours. |
| Weekdays without a calendar date? | The days are ignored and the hours apply every day (validator warning), so a missing date never closes a shop for good. |
| Span across midnight? | Belongs to the day it starts on. |
| Two ways to the same scene? | A Game Master move is only refused when every unlocked way is closed. |

## Data

* `WorldExit.access` (JSON, nullable; migration `a7c9e1b3d5f8`): `{open_hours: [["08:00",
  "18:00"]], days?: ["MON"], requires_npc_present?: "NPC_ID", closed_text?: "..."}`. At most 4
  spans, `closed_text` holds 255 characters. `normalize_access` returns `None` when neither hours
  nor a character are left.
* Session: `entity_states["__exit_access__"]` = `{"FROM:TO": {mode, text}}`, the script
  overrides. Part of every checkpoint.

## Evaluation

`engine/rules/exit_access.py` holds the rules, `engine/interaction/exit_access_flow.py` reads the
session. `closed_exits` is the one check behind:

| Way | Behaviour when closed |
| --- | --- |
| Exit tile, `/traverse_exit` | System message with the closed text, no scene change, no hooks |
| `POST` traverse endpoint | 403 with the closed text |
| Game Master scene change (Pass 1.5, `guardrails/exits.py`) | Reverted; the closed text is a rule violation for Pass 2 |
| Fast travel | Not part of a route; a journey stops in front of an exit that closed on the way |
| Play-Agent | The known map marks the exit as closed, `/travel` and `/go` avoid it |

The Game Master reads the state in the exit list: `[CLOSED, OPENS 08:00]`. There is no Pass 1
field and no prompt block of its own.

Map edges carry `closed` (`"closed, opens 08:00"` or `null`) and `closed_from` (the outer scene).
The client shows the badge only on the side where it applies. A click on a closed exit still
asks the server, because the client's state may be one clock tick old.

## Scripts

`tw.exits.set_access(from, to, "open" | "closed" | "auto", text=None)` records
`ScriptChangeset.exit_access_ops`; every changeset applier replays them with
`apply_exit_access_ops`. An override beats the exit's own rule and also works on exits without
one, and while the feature module is off.

## Feature module

`exit_access` in the [feature registry](feature_modules.md). `off` ignores the rules; `clock` set
to `off` ignores the hours.

## Authoring

* Editor: exit page, **Lock & Access** tab, *Opening hours*.
* Blueprint: `open_hours`, `open_days`, `open_with`, `closed_text` on `[Exit]`.
* Validator: `exit_access_unknown_npc` (error), `exit_hours_without_clock` and
  `exit_days_without_date` (warnings).
