# Dice checks and NPC reactions (rpg mode)

Status: W1 to W5 are built (see [ROADMAP.md](../../ROADMAP.md), Phase W).

The dice decide in three places: risky free-text actions, risky answers in choice dialogs, and how an NPC reacts. The engine rolls and enforces the result. The language model only recognises that a roll is needed and narrates what came out of it.

Decided: the chance is shown before the choice, a narrow result is a grade of its own, players see an NPC's reaction but its dice only in the system log, W1 applies to all rpg adventures, and rolling again after loading a save is allowed.

## 1. The check (`backend/engine/checks/core.py`)

`d20 + attribute + bonus` against a fixed level. The attribute is the full effective value (equipment and status effects included).

| Level | Target | Chance with attribute 8 | 10 | 14 | 16 |
| --- | --- | --- | --- | --- | --- |
| `easy` | 16 | 65 % | 75 % | 95 % | 95 % |
| `medium` | 20 | 45 % | 55 % | 75 % | 85 % |
| `hard` | 24 | 25 % | 35 % | 55 % | 65 % |
| `very_hard` | 28 | 5 % | 15 % | 35 % | 45 % |

A 20 always succeeds and a 1 always fails, so a chance is between 5 and 95 %. The shown chance counts full successes; `narrow_chance` (up to 15 %) comes on top.

| Grade | When | Meaning |
| --- | --- | --- |
| `critical` | rolled 20 | goal reached, something small goes better |
| `success` | target reached | goal reached |
| `narrow` | missed by at most 3 | goal reached at a price (default: one step of the NPC's attitude, else 10 stamina; nothing for charisma without such an NPC) |
| `failure` | missed by more | goal not reached |
| `fumble` | rolled 1 | goal not reached, and it makes things a little worse |

Bonuses are steps of +2 or -2, together at most ±6.

## 2. Checks in a turn (`backend/engine/turn/check_flow.py`)

Pass 1 names the check in `requested_skill_checks` (`stat`, `difficulty`, `reason`, `affects`, `help_id`) and reports the state changes of a success as usual. Only the first request of a message is rolled.

1. `help_id` gives +2 when it is a carried item or an unlocked talent; the engine verifies it.
2. The die is rolled and saved in the open-turn marker (`die`). If the turn breaks off, the retry gets the same die.
3. On a failure `checks/gating.block_gains` takes out what depends on the check: the changes named in `affects`, or every gain of the message when no named ID occurs in it (scene change, unlocked exits, items, entity changes, discoveries, soft rules, memories, positive vitals). Quests, awards, chapter and adventure completion are always taken out. Costs stay (time, stamina, used and given items, conditions).
4. The guardrails run afterwards as before. A success never bypasses a lock, code or rule.
5. A blocked check also skips the small-model discovery of hidden things, before and after the narration.
6. Pass 2 gets a `CHECK RESULT` reminder; the draft of Pass 1 is replaced on a failure.

Story mode uses the same levels but keeps its state changes. Chat mode and combat are unchanged.

**Trying again:** `entity_states["__checks__"].failed` remembers failed attempts (scene, attribute, targets) with a fingerprint of the hero's inventory, the active chapter and the attributes. The same attempt fails again without a roll until the fingerprint changes.

**Feature module `checks`:** `auto` is on outside chat mode. `off` takes the field and the rules out of Pass 1. Checks an author wrote always roll.

**Debug:** `/debug dice N` sets the d20 of the next check (turn, dialog or `tw.checks.roll`).

## 3. Checks on dialog answers (`backend/engine/checks/dialog_checks.py`)

```python
{"label": "I belong to the delivery.",
 "check": {"stat": "charisma", "difficulty": "medium",
           "bonuses": [{"label": "Forged papers", "value": 2, "if": "tw.player.has_item('PASS')"}]}}
```

- The client gets the odds with the dialog (`options[].check`, computed when the dialog is read, so they are always current).
- The engine rolls in `DialogChoiceResolver.resolve`. The handler reads the result in `dialog_choice["check"]` (`success` is also true for a narrow success; `partial`, `critical`, `fumble`, `grade`, `roll`, `total`, `chance`). The endpoint returns it as `check`, and the client shows the rolling d20 before the story goes on.
- In a tree, a failure leads to `fail_node` (without one the conversation ends) and runs `fail_script` instead of `script` and `action`. `partial_node` is optional.
- A failed answer is locked (`locked: true`, 409) until something changed. `"retry": True` allows it again at once. When every answer would be locked, none is.
- `"partial_cost": False` leaves the price of a narrow success to the author's code.
- The Play-Agent sees the chance and never gets locked answers.

`tw.checks.roll(stat, difficulty, reason, bonuses)` rolls a visible check inside a script; `tw.checks.chance(...)` returns the chance without rolling.

## 4. Attitude and reactions (`backend/engine/attitudes/`)

An NPC with `attitude` in its metadata (`hostile` -2, `wary` -1, `neutral` 0, `friendly` 1, `devoted` 2) keeps a lasting attitude towards the hero. NPCs without it have none until a script gives them one. Feature module `npc_attitude`, rule mode rpg only.

**State:** `entity_states["__attitudes__"]` = `{NPC_ID: {name, value, met, spent}}`. `seed_attitudes` copies the start values at session start and, for NPCs that join later (dynamic scenes, new regions), before Pass 1. Everything else reads the record only.

**Where it counts**
- Checks aimed at the NPC (`npc_id` in Pass 1's request, `npc` or the speaker in a dialog): each step is a bonus of 2.
- A narrow success on that NPC costs one step of attitude instead of stamina, until it is hostile.
- `NPC ATTITUDE` in the CURRENT STATE of both passes, for present NPCs only.
- The NPC's card and hover card (`attitude: {value, label}`).

**Reaction roll** (`reaction.py`, `turn/attitude_flow.py`): 2d6 + attitude, at most one per message.

| Total | Reaction | Attitude |
| --- | --- | --- |
| up to 3 | openly hostile | -1 |
| 4-5 | dismissive | |
| 6-8 | matter-of-fact | |
| 9-10 | forthcoming | |
| from 11 | helpful | +1 |

It is rolled at the first meeting (the player turns to the NPC; charisma from 14: +1, up to 7: -1) and when Pass 1 reports a provocation (-2) or a real favour (+2) in `npc_reactions`. Each kind counts once per NPC, chapter and scene. It is not rolled where something is authored: an `on_interact` trigger, an open choice, a fight, an NPC that attacks on sight, a recruited companion, or a check on the same NPC in this message.

The result is a one-time direction for the narrator. It never starts a fight; an author who wants one lets the NPC's attack rule read the attitude (`attack_guard: tw.npcs.get("BROM").attitude <= -2`). The player sees the reaction and a changed attitude; the 2d6 stand in the system log only (`[2d6]` line).

**Scripts:** `tw.npcs.get("BROM").attitude`, `.attitude_label`, `.change_attitude(-1, reason="...")`, `.react(modifier=0, reason="...")`, recorded in `ScriptChangeset.attitude_ops` and replayed with `apply_attitude_ops`.

## 5. Conversation goals and checks on places (`backend/engine/checks/authored.py`)

An author can place checks on a character, object, scene or exit. On a character they are conversation goals: what the player may talk it into. All use one shape, up to 8 per owner:

| Field | Meaning |
| --- | --- |
| `id`, `attempt` | Name and what the player tries ("Get Brom to talk about the passage"). |
| `stat`, `difficulty`, `bonuses` | As in section 3. Without a stat: charisma. |
| `guard_expression` | The check only exists while it is true. |
| `secret` | What a success reveals. No prompt holds it before. |
| `outcomes` | One stage direction per grade (`critical`, `success`, `narrow`, `failure`, `fumble`). |
| `on_success_script`, `on_failure_script` | Inline scripts with `check` (the result, e.g. `check["grade"]`) in scope. |
| `retry` | May be repeated although nothing changed. |

Stored in `metadata_json["checks"]` of an entity and in the columns `WorldScene.checks` / `WorldExit.checks`. `metadata_json["red_lines"]` of a character lists what it never does; both passes see it and there is no roll.

**In a turn** (`backend/engine/turn/authored_check_flow.py`): the CURRENT STATE of Pass 1 lists the open checks of the scene, its exits, the visible characters and objects and the carried items as `OWNER.ID: attempt` (an exit is `FROM_TO_TARGET`), without level or secret. Pass 1 only answers with `check_id`; attribute, level and bonuses are the author's. A check aimed at a character also counts its attitude. The scripts run first in the settlement phase, so a script may open a lock; the die itself never does. When a check on a locked exit or container succeeds and has a success script, the guardrails drop Pass 1's own unlock or move through it without a violation (`lock_left_to_script`): only the script decides, and the narrator is not told that a key is missing. A success is kept in `__checks__["solved"]`: the check is not offered again and its secret stays known while the owner is present. A repeated failure without a new situation runs nothing.

Rule mode rpg only. With the module `checks` off, authored checks still roll, those the Game Master comes up with do not.

**Authoring:** AI fix and change sets (`checks`, `red_lines`), the blueprint keys `check` and `red_line`, the World-Builder schema, `.adv` import and export. Scripts and conditions are syntax-checked.

## 6. Tools

- **Editor** (`frontend/src/components/editor/checks/`): conversation goals and red lines on a character's **Conversations** tab, checks on an item's and a scene's advanced tab and on the exit form. The difficulty shows the chance of the preselected character.
- **Validator** (`backend/core/world_validation/dice_checks.py`): `checks_need_rpg` (checks outside rule mode rpg), `check_without_consequence` (repeatable and a failure costs nothing), `check_blocks_main_path` (a flag or variable that a chapter's end or the victory waits for is only set by the success of one check). The last one reads `tw.flags.set` / `tw.vars.set` with a literal name; it does not see other dependencies.
- **World-Builder and blueprint**: section 5, with the rule to use at most two to four checks and never as the only way forward.
- **Play-Agent**: sees the chance of risky dialog answers and the attitude of present characters, like a player.

## 7. To measure

One short run with a real model (four messages, one adventure) worked as designed: Pass 1 named the authored check for a talk attempt and for a climb, a plain greeting rolled no check (only the first-meeting reaction), and a demand against a red line was refused without a roll. That is a smoke test, not a measurement: how often Pass 1 asks for a check over a whole adventure and how many tokens the new prompt blocks cost per turn is still open.
