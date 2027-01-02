# Resting and Waiting

Status: implemented (command, action bar, dialog, rest items, resting rules in the editor).

Daily routines, opening hours, day phases and timed scripts all follow the in-game clock. A rest
lets the player move that clock on purpose: a few hours until the shop opens, or a whole night.

## Decisions

| Question | Decision |
| --- | --- |
| What does bare `/rest` do? | In the play view it opens the Rest dialog while the clock runs. Sent to the server as is (clock off, Play-Agent, MCP), it stays the short rest the Game Master judges. |
| How long can a rest be? | With `/rest` at most 24 hours, or 24 primary units in time systems without a time of day; the author can narrow the range. Items may jump up to 31 days. |
| Does it restore HP, stamina or mana? | Only what the author sets (share of the maximum per hour). Without settings it only passes time; status effects run on. |
| Can it kill? | Not through status effects: they stop at 1 HP, like on a journey. A script can still end the story. |
| Can it be interrupted? | Yes, by a time event that needs the player: an open choice, a fight, a move to another scene, a stopped clock or the end of the story. |
| When is it refused? | Resting (or the command) switched off by the author, clock or its feature module off, clock paused (`tw.time.pause()`), or a choice is open. In a fight `/rest` keeps its own meaning (skip the turn). |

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

### Full-screen animation

Once the time has passed and before the narration, the turn stream sends the event `rest`
(`engine/turn/rest_scene.py`): `ticks` that really passed (negative: back), `duration` as text,
`start_minute` and `phase_starts` (both `null` without a time of day), `interrupted` and `item_name`.
Every rest sends it: `/rest <duration>`, rest items, and the Play-Agent's rests. Bare `/rest` sends
`ticks: 0` before the Game Master judges it. A refused rest and `/rest` in a fight send nothing.

`RestOverlay.vue` then covers the whole screen for about eight seconds: an hourglass sways and glows
in front of a drifting pattern of the active skin, and sand runs through it. Sun and moon wander
around it on a dial of 24 hours with a trail of the time that passed, the light of the background
follows the parts of the day, and the clock runs to the new time. When time turns back, all of it
runs backwards. A click, a tap, Space, Enter or Escape skips it. Speech, cut-scenes and the ending
wait until it is gone (`useRestCurtain.ts`); the story is written behind it. More than a day turns
the dial once plus the remainder. Without a time of day the dial is only a picture: an evening turns
into a morning. With reduced motion, one still picture of the new time is shown.

Files in `components/game/rest/`: `restSky.ts` (time, dial, light), `restThemes.ts` (light and
pattern per skin), `restSand.ts` (falling grains). The pattern is a CSS mask, so it always has the
skin's accent color. A new skin needs an entry in `REST_THEMES`. The picture is
`assets/rest/hourglass.webp`; the pixel skin has its own coarse version.

## Resting rules of an adventure

`time_config["resting"]` (the session copies it like the other clock settings; helpers in
`engine/rules/resting.py`). Missing values mean the behavior described above, so adventures without
the block do not change.

| Field | Meaning |
| --- | --- |
| `enabled` | Off: neither `/rest <duration>` nor items move the clock. |
| `command_enabled` | Off: no Rest card and no `/rest <duration>`; only items let time pass. |
| `min_duration`, `max_duration` | Range of `/rest`, e.g. `30m` and `8h`. |
| `effects` | `hp_per_hour`, `stamina_per_hour`, `mana_per_hour` (0 to 100 % of the maximum per hour or unit), `apply_status_effects`, `cure_status_effects` (IDs of the adventure's catalog), `min_duration` (a shorter rest changes no status effect). |

Recovery counts the time that really passed, also of an interrupted rest. Status effects are only
set and cured by a rest that nothing interrupted. Code: `engine/turn/rest_effects.py`.

## Rest items (`TIME_SKIP`)

A bed, a campfire, a shady tree or an hourglass is an item of the type `TIME_SKIP` with
`metadata_json["time_skip"]`:

| Field | Meaning |
| --- | --- |
| `options` | Up to 12 ready-made times `{label, duration}`. Durations: `6h`, `until 07:00`, `until morning`, and back in time `-2h`, `back to 20:00`. |
| `free_choice`, `min_duration`, `max_duration` | The player may also pick any time in this range; a negative start goes back. |
| `effects` | Own recovery and status effects, or `null` for those of the adventure. |

Selecting the item (or **Use** in its menu) opens `TimeSkipPanel.vue`, which sends
`/time_skip <item> | <duration>`. `engine/turn/time_skip_flow.py` accepts only what the item offers,
in reach (scene or inventory) and outside a fight, asks the item's `use` guard, spends its resource
and hands over to `rest_for`. The Game Master sees `[Skips time: ...]` at the item, but never moves
the clock for it: free text such as "I lie down" stays a normal message.

### Back in time

Only the clock goes back (`engine/rules/clock_rewind.py`). Events, items and conversations stay as
they are; this is no save state.

* It stops at the time the adventure started.
* Waiting script timers and status effects keep the time they have left.
* `on_time_reached` scripts whose time lies ahead again fire again.
* Routines, opening hours, day phases and scene images follow the new time.
* Nothing is restored, and the adventure's status effects do not apply; an item's own ones do.

## Script trigger `on_rest`

Runs once after every rest and time skip, after the effects and before the narration, also after an
interrupted one. The target is the ID of a `TIME_SKIP` item, or empty for every rest. The variable
`rest` holds `minutes` (negative: back), `is_rewind`, `interrupted`, `item_id` and `label`.

## Editor

The **Resting** page (`components/editor/pages/RestingPage.vue`) holds the rules and the `on_rest`
scripts; the item form has its own section (`entity/ItemTimeSkipSection.vue`). Both use
`utils/restSettings.ts`. The validator reports items without the clock, without any time, and with
durations nobody can read (`core/world_validation/resting.py`).
