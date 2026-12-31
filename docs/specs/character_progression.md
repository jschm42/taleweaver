# Character Progression (Phase P)

Status: accepted concept, not implemented. Issues [#228](https://github.com/jschm42/taleweaver/issues/228) to [#232](https://github.com/jschm42/taleweaver/issues/232), milestone [Phase P](https://github.com/jschm42/taleweaver/milestone/9).

Progression is an optional adventure module (`progression`, rule mode `rpg` only, off by default). When it is on, earned XP leads to levels, every level gives attribute points to distribute and raises HP / stamina / mana, and enemies get stronger by a percentage per hero level. All runtime state lives in the session; templates never change.

## 1. Current state (Dec 2026)

- XP is `Avatar.exp`, added directly in seven places (quests, chapters, combat victories, unlocks, the turn state applier, `tw.player.add_xp`, `/debug exp`). There is no level.
- XP is also the leaderboard score (`leaderboard_api.py`, `crud_profile.py`) and a currency: a chapter walkthrough costs 150 XP (`walkthrough_reveal.py`).
- Attack rolls are d20 + the full attribute value against AC (`skill_check.roll_attack`); attributes add no damage. All 47 attackable NPCs in the catalog have AC 10 and attributes 10, so the hero almost always hits and more attribute points barely matter in combat.
- Skill checks are d20 + the full attribute against a DC chosen freely by Pass 1 (no DC guidance in the prompt).
- Catalog XP budgets (quests + chapters + enemies) range from 750 to 3,730 XP.
- `rule_engine.RESOURCE_CAP` (200) clips script heals instead of the avatar's maximum.

## 2. Configuration

`AdventureTemplate.progression` (JSON); missing or `enabled: false` means today's behaviour.

```json
"progression": {
  "enabled": true,
  "max_level": 10,
  "curve": "auto",
  "curve_share": 0.85,
  "xp_table": null,
  "points_per_level": 2,
  "attribute_cap": 20,
  "vitals_per_level": {"hp": 10, "stamina": 5, "mana": 5},
  "heal_on_level_up": true,
  "allow_respec": false,
  "attribute_damage_bonus": true,
  "enemy_scaling": {
    "enabled": true,
    "percent_per_level": 8,
    "max_percent": 80,
    "affects": ["hp", "damage", "hit", "ac"],
    "companions_scale": true
  }
}
```

`vitals_per_level` values are percent of the hero's starting maximum. The module is registered in the feature registry (#185). Manifest format 1.7.0 exports `progression` and the NPC fields `design_level` / `level_scaling`.

Session state: `entity_states["__progression__"]` with `level`, `xp_earned`, `unspent_points`, `allocations` (per level), `curve` (thresholds frozen at session start) and `xp_sources`. It is part of every checkpoint.

## 3. XP and the level curve

- Every XP source calls `engine/rules/progression.grant_xp(owner, amount, source)`. It adds to `exp` (balance and score, as today) and, for positive amounts, to `xp_earned`, then checks for a level-up.
- Spending (walkthroughs) lowers only `exp`. A level is never lost.
- Each keyed source (`quest:<id>`, `npc:<id>`, `unlock:<id>`) rewards once. Script XP without a key always counts.
- XP budget = `exp_reward` of all quests and chapters + enemy XP (as combat computes it) + unlock XP.
- Auto curve: threshold(L) = budget x `curve_share` x ((L - 1) / (max_level - 1))^1.5, rounded to 10. Without `max_level`: budget / 250, clamped to 3..10. Example: 1,550 XP and max level 6 gives 120 / 330 / 610 / 940 / 1,320.
- `curve: "table"` uses `xp_table` instead.
- The curve is frozen at session start. Regions taken in later (`/expansion`) may extend it, never move existing thresholds.
- Several levels at once are allowed; points add up.

## 4. Level-up

1. `grant_xp` raises `level` and `unspent_points`, raises the maximum vitals and refills them with `heal_on_level_up`.
2. During a fight the level-up waits until the fight ends.
3. A system chat message (no LLM call); the XP display shows a badge until all points are spent.
4. `on_level_up` scripts run (target id = new level); a `LEVEL_UP` checkpoint is queued.
5. The player spends points in the character sheet (tab "Level-up") or with `/levelup <attr> [<attr> ...]`; both use `POST /{game_id}/progression/allocate` (owner check, not during a fight or an open dialog).

Rules: points go to STR, DEX, INT, WIS and CHA, never AC (AC comes from equipment). `attribute_cap` limits the base value; equipment and status effects may exceed it. Unspent points never expire. With `allow_respec` the player can reset all allocations at once.

## 5. Attributes in combat (progression mode only)

With `attribute_damage_bonus`, a hit adds (attribute - 10) // 2 damage by weapon category: MELEE uses STR, RANGED uses DEX, MAGIC uses INT. WIS gives a save against negative on-hit effects. Enemies and companions use the same rule. Adventures without the module are unchanged.

Checks use the fixed levels of [dice checks](dice_checks.md) (16, 20, 24, 28), so every attribute point is worth 5 percentage points. Pass 1 does not see the hero's level, so the levels are not rubber-banded.

## 6. Enemy scaling

```
f = 1 + min(percent_per_level * max(0, hero_level - design_level), max_percent) / 100
```

- One factor for all enemy values: HP x f, damage bonus = average damage dice x (f - 1), attributes x f, AC x f (each part can be switched off in `affects`).
- Applied at combat start (`turn/combat/combatants._build_enemy_entry`) and to the target AC of Pass 1 attacks outside combat. The factor is stored in the combat state and shown on the enemy card.
- Always computed from base values: the session stores damage taken, not absolute HP, so a second fight does not scale twice.
- NPC `design_level` (default 1): the hero level the NPC is built for; it never gets weaker than authored. `level_scaling: false` keeps fixed values.
- Companions scale with the same factor when `companions_scale` is on.
- XP rewards do not scale.

Example (hero 100 HP, STR 12, 1d8, all points into STR up to 20; enemy 50 HP, AC 10, design level 1, 8 %):

| Level | Hero HP | Hero avg. damage | Enemy factor | Enemy HP | Enemy AC | Hits to win |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 100 | 5.5 | 1.00 | 50 | 10 | 10 |
| 3 | 120 | 7.5 | 1.16 | 58 | 12 | 8 |
| 5 | 140 | 9.5 | 1.32 | 66 | 13 | 7 |
| 7 | 160 | 9.5 | 1.48 | 74 | 15 | 8 |
| 10 | 190 | 9.5 | 1.72 | 86 | 17 | 9 |

The defaults are a starting point; a simulation test with `agent/agent_combat_math.py` checks them before release.

## 7. Authoring, scripting, agent

- Editor: module card with curve preview from the computed XP budget; NPC combat tab with `design_level`, `level_scaling` and a preview.
- Validator: module on outside rpg; budget too small for level 2; a boss above the reachable max level.
- World-Builder / blueprint: `[World] progression: on`, `max_level`; NPC key `level`.
- Scripting: `tw.player.level`, `tw.player.xp_earned`, `tw.player.unspent_points`, `tw.player.grant_points(n)`, trigger `on_level_up`; guards may read `player.level`.
- Prompts: one line "Level N" in the character sheet of both passes, only with the module on.
- Play-Agent: allocates deterministically (hit stat of the equipped weapon up to the cap, then DEX, then WIS); `/levelup` in its prompt.
- Library heroes: progression stays in the session; the library character is not changed.
- Debug: `/debug level N`, `/debug points N`.

## 8. Later: skills

Talents and special attacks already have unlock rules. Skills can build on them with `unlock_level`, skill points per level, skill trees per character and ranks per skill, using the same `__progression__` state.
