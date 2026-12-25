# NPC Daily Routines

Status: implemented (issues #192, #193, #194; source: discussion #172, idea 1.2).

Without a routine only the Game Master or a script moves an NPC, so everybody outside the
player's scene stands still. A routine gives an NPC time windows: where it is, what it does and
what it wears. The engine moves it with the in-game clock, without an extra LLM call.

Authoring syntax: [world-builder-syntax.md](../world-builder-syntax.md#npc-daily-routines).
Scripting API: [scripting_engine.md](../scripting_engine.md#twnpcs).

## Decisions

| Question | Decision |
| --- | --- |
| Where is an NPC outside all windows? | At its own start scene, with its start position. |
| Two windows overlap? | The first one in the list wins, so exceptions (market day) go above the rule. |
| A window crosses midnight? | It belongs to the day it starts on: `22:00-07:00` on `FRI` ends on Saturday at 07:00. |
| Same start and end? | A full day. |
| Weekdays without a calendar date? | Windows with `days` never match (validator warning). They need a start date in `time_config` or a session start date. |
| Game Master or script moves the NPC? | The move holds until the next window begins or ends. |
| The player is in the scene? | Nobody vanishes. The narration shows the leave-taking, the move follows after it. |
| Clock off? | Routines do nothing (validator warning). World generation switches the clock on when an NPC has a routine. |

## Data

* NPC `metadata_json.routine` (max. 12 windows): `[{from, to, scene_id, days?, position?,
  activity?, outfit?}]`. Times are `HH:MM`, `days` a list of `MON` ... `SUN` (missing = every
  day); `position` and `outfit` hold 80 characters, `activity` 120.
* NPC `metadata_json.stay_while_engaged` (only `true` is stored): the NPC stays as long as the
  player keeps dealing with it, and leaves with the first message that does not.
* Sequence field `routines_paused`: routines stand still while the chapter is active.
* Session: `entity_states["__routines__"]` = `{scene, npcs: {ID: {key, home, home_position,
  leaving?, paused?, override?}}}`, part of every checkpoint. `key` is the last window border
  the NPC was placed for; an NPC only moves when it changes.

## Evaluation

`engine/rules/npc_routines.py` holds the rules (`due_location` is a pure function of routine,
start scene and `DayMoment` from `engine/time/day_clock.py`), `engine/turn/npc_routine_flow.py`
the turn side:

1. `seed_routines` (session start, after the init scripts) places the NPCs for the start time.
   An NPC the init script moved stays there until its next window change.
2. `prepare_routines` (each player message, before the narration): when the player has just
   arrived in the scene, everybody is simply where the routine puts them. Otherwise an NPC due in
   this scene comes in, and one due elsewhere is marked `leaving`; Pass 2 gets a one-time reminder
   for each.
3. `settle_routines` (end of `run_due_time_events`: narration tick, travel, fast travel, debug and
   script clock changes) moves NPCs between scenes the player does not see, and those marked
   `leaving`.

Nothing moves during a fight, while a choice dialog is open or in a chapter with
`routines_paused`. Missed moves are caught up because the due place is computed from the clock.
The active companion, hidden and defeated NPCs are skipped, and so are windows whose scene is not
in the session.

## What the Game Master learns

Pass 2 gets an NPC ROUTINES block (`engine/rules/npc_routine_prompt.py`) only when it has
something to say: activity and outfit of the present NPCs, and the usual place of absent ones (at
most five) that the player's message names or a present NPC has a relation to. The usual place is
the routine's, not a live position. An NPC the story moved elsewhere or a script paused is not
described by its routine.

## Scripts

`tw.npcs.get(id).routine` (`engine/scripting/npc_routine_proxy.py`) records
`ScriptChangeset.routine_ops`; every changeset applier replays them with `apply_routine_ops`.

## Feature module

`npc_routines` in the [feature registry](feature_modules.md). `off`, or `clock` set to `off`,
stops the routines. The module adds no Pass 1 field.

## Authoring

* Editor: NPC dialog, **Movement** tab, *Daily routine* (24 hour timeline, templates day job /
  night shift / retired). Chapter dialog: *Daily routines stand still*.
* Blueprint: `routine:` (repeatable) and `stay_while_engaged:` on `[NPC]`, `routines_paused:` on
  `[Sequence]`.
* Validator: `routine_unknown_scene` (error), `routine_without_clock` and
  `routine_days_without_date` (warnings).
* `.twe` imports drop windows whose scene does not exist in the target adventure.

## Not part of this

Opening hours of exits ([exit_opening_hours.md](exit_opening_hours.md)), day and night images of
scenes ([scene_image_variants.md](scene_image_variants.md)). There is no separate list of "usual
scenes": the start scene is the fallback.
