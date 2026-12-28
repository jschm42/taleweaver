# Exit Opening Hours and "NPC Present" Access

Status: implemented (issue #195; source: discussion #172, idea 1.3).

A shop that closes at night is not a locked puzzle door. `WorldExit.access` says when the way in
is open, separate from `is_locked`: a closed exit has nothing to solve, the player comes back
later or finds the person who lets them in.

Authoring syntax: [world-builder-syntax.md](../world-builder-syntax.md#exit-opening-hours).
Scripting API: [scripting_engine.md](../scripting_engine.md#twexits).

## Data

`world_exits.access` (JSON, nullable; migration `a8c0e2f4b6d9`):

```json
{
  "open_hours": [["08:00", "12:00"], ["14:00", "18:00"]],
  "days": ["MON", "TUE", "WED", "THU", "FRI"],
  "requires_npc_present": "MARA",
  "closed_text": "The shutters are down."
}
```

Up to 4 windows; every field is optional, but `closed_text` alone closes nothing and is dropped.
Without `closed_text` the player reads "It is closed."

## Decisions

| Question | Decision |
| --- | --- |
| Which direction? | Only from `from_scene_id` to `to_scene_id`. The way back is always open, so nobody is trapped in a shop after closing time. |
| A window crosses midnight? | It belongs to the day it starts on, like NPC routines (`engine/time/day_windows.py` serves both). |
| `days` without hours? | Open all day on these days. |
| Weekdays without a calendar date? | Never open (validator warning). |
| No running calendar clock? | Hours are ignored, the exit is open (validator warning). `requires_npc_present` still applies. |
| Where must the NPC be? | In one of the exit's two scenes, by its session position. Hidden or defeated counts as absent. |
| The NPC does not exist? | The rule closes nothing (validator error). |
| Hours and NPC? | Both must be met. |
| Key? | Carrying `item_to_unlock` opens the exit at any time. |
| Script? | `tw.exits.set_access(from, to, "open" \| "closed" \| "auto", reason)` overrides the rule in that direction. |
| Two exits to the same scene? | A Game Master move stands while one of them is open. |

## Evaluation

`engine/rules/exit_access.py` holds the pure rules: `ExitGate.closure(exit, from_scene_id)` returns
a `Closure` (text and next opening time) or `None`. `engine/interaction/exit_access_flow.py` loads
the gate of a session (clock, carried items, NPC positions, script overrides).

* `/traverse_exit` and the REST endpoint (403) refuse a closed exit with its text.
* Pass 1.5 (`guardrails/exits.py`) reverts a Game Master scene change through a closed exit and
  reports the text as rule violation, so Pass 2 narrates the closed door.
* Fast travel and the Play-Agent's `/travel` treat closed exits as blocked. Every hop is checked
  again, so a door that closes on the way ends the trip in front of it.
* Script overrides live in `entity_states["__exit_access__"]` (`FROM:TO`), part of every
  checkpoint; `ScriptChangeset.exit_access_ops` is replayed by every changeset applier.

## What is shown

* Exit list of both passes: `[CLOSED, OPENS 08:00]`; the narration also gets the closed text.
* Map API: edges carry `closed` = `{from, text, opens_at, opens_day}` or `null`. The passages
  tiles carry an "Opens 08:00" badge; the hover card and the map show "Closed, opens 08:00".

## Feature module

`exit_access` in the [feature registry](feature_modules.md). `off` opens all exits; with `clock`
off only the hours stop to count.

## Authoring

* Editor: exit page, **Lock & Access** tab, *Opening hours*.
* Blueprint: `open_hours:`, `open_while:` and `closed_text:` on `[Exit]`. World generation switches
  the clock on when an exit has hours.
* Validator: `exit_access_unknown_npc` (error), `exit_hours_without_clock` and
  `exit_days_without_date` (warnings).
