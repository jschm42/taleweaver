---
slug: combat
title: Combat
category: Combat
order: 10
summary: Initiative, attack cards, abilities, fleeing, loot — and how to read the fight dialog.
contexts: [combat]
related: [character-and-inventory, playing, interface]
---

## How a fight starts

Combat begins when you attack a character (context menu **Attack**, `/attack <name>` or a
spoken threat the engine resolves as an attack) or when a script starts a fight. All hostile
characters in the scene roll initiative; bystanders can be drawn in when an area attack or a
script involves them.

![Combat dialog](/help/combat-dialog.jpg)

## The fight dialog

During combat the regular chat is limited to combat actions: **Attack**, **Run**, **Rest** and
`/consume <item>`, plus special abilities. The dialog shows the initiative order, the
fighter cards with health and status, the enemy's target intent and the combat log. On a
phone the scroll button in the header opens the log.

- **Attack** — pick a target and an attack card. The engine rolls the attack against the
  target's armour and rolls damage. Stronger hits and criticals show up in the arena and the
  battle log.
- **Special abilities** — spend mana, stamina or a limited use to trigger a talent, spell or
  AoE attack. Some abilities hit one target, splash to neighbours or hit all enemies and
  allow a saving throw.
- **Items** — use a consumable (potion, bandage) from the item tray.
- **Rest** — skip your turn to recover a little stamina (costs your action).
- **Run** — try to escape. Success depends on the situation; not every fight can be fled.

## Status effects and turns

Abilities, weapons and scripts apply effects such as burning, bleeding, stunned, shielded or
strengthened. Hover a status icon to read its tooltip. Effects tick down at the end of the
affected fighter's turn. Companions fight on your side: a tactician automatically targets the
weakest enemy, heals when needed and follows the focus target you mark.

## Loot and after the fight

When the last enemy falls, the loot dialog opens.

![Loot dialog](/help/loot-dialog.jpg)

Search fallen opponents and containers, inspect items before taking them, then **Take** what
you want and leave. Unclaimed items stay where they are for later. Victory grants XP and may
complete quests or chapters.

In some adventures defeated enemies return after a while, usually once you have left the place,
or new ones take over. A road that was safe this morning may not be safe tonight.

If the hero falls, the adventure ends according to its defeat rule; checkpoints and the
**Log** page let you return to an earlier moment if the adventure allows it.
