# Resting and Waiting

Status: implemented (command, action bar, dialog). Rest items are planned, see the end.

Daily routines, opening hours, day phases and timed scripts all follow the in-game clock. A rest
lets the player move that clock on purpose: a few hours until the shop opens, or a whole night.

## Decisions

| Question | Decision |
| --- | --- |
| What does bare `/rest` do? | In the play view it opens the Rest dialog while the clock runs. Sent to the server as is (clock off, Play-Agent, MCP), it stays the short rest the Game Master judges. |
| How long can a rest be? | At most 24 hours, or 24 primary units in time systems without a time of day. |
| Does it restore HP, stamina or mana? | No. It only passes time; status effects run on. |
| Can it kill? | Not through status effects: they stop at 1 HP, like on a journey. A script can still end the story. |
| Can it be interrupted? | Yes, by a time event that needs the player: an open choice, a fight, a move to another scene, a stopped clock or the end of the story. |
| When is it refused? | Clock or its feature module off, clock paused (`tw.time.pause()`), or a choice is open. In a fight `/rest` keeps its own meaning (skip the turn). |

## Command

`/rest <duration>`: `8h`, `1h 30m`, `1:30`, `45 minutes`, a bare number (hours, or units), or
`until` with `HH:MM`, `dawn`, `morning` (start of the day phase), `noon`, `evening`, `night` or
`midnight`. The day phases are the adventure's own (`time_config.day_phases`). A time that is right
now means the same time tomorrow. Rules: `engine/rules/rest_time.py`.

## Turn

`engine/turn/rest_flow.py`, reached from `turn_manager` after the combat check:

1. The message is saved (the story feed hides it) and the narration tick is dropped: the rest
   replaces it, like travel time.
2. The clock goes from time event to time event (`game_clock_flow.next_time_event`), and each stop
   calls `run_due_time_events`: scripts and timers run at their own time, status effects tick,
   routines settle. A rest has at most 24 parts, so a timer that fires every minute runs up to 24
   times, not once per minute of the night.
3. After an event that needs the player the rest ends there.
4. `forget_routine_scene` makes the next narration treat the scene as a new arrival: everybody is
   where the routine puts them, and nobody takes their leave for a window that began hours ago.
5. A system line says how long the rest was, then one narration tells it, in the same mode as an
   arrival (no scene changes by the Game Master, no `on_interact`, Pass 1 only when the story's
   progress needs its judgement). `manager.clock_settled` keeps the Game Master from adding time.

The time has passed before the narration starts. A failed narration is therefore reported as a
system line, not as a turn error: the error's retry button would skip the time twice.

## Client

The sheet carries `can_rest` (clock on and not paused). Then the action bar shows the **Rest** card,
and the card, the hero's context menu and a typed `/rest` open `RestPanel.vue` at the end of the
story feed (`useRestPanel.ts`, numbers in `utils/restTime.ts`). Presets are 1, 4 and 8 hours, until
morning and until nightfall; a slider covers 30 minutes to 24 hours. The dialog is client state:
closing it costs nothing, and nothing is stored in the session.

## Planned: rest items

A bed or a campfire should trigger such a rest. `rest_for(manager, ticks, language)` takes plain
ticks for that reason: an item only has to decide where resting is possible, which durations it
offers and what else it does (for example recovery), then call it.
