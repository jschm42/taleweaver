---
slug: talewyrd
title: TaleClash
category: Cards & Dice
order: 10
summary: The built-in card-and-dice duel: decks, dice, paths and how a turn plays out.
contexts: [talewyrd]
related: [getting-started, settings-and-models]
---

## What it is

**TaleClash** is TaleWeaver's own collectible card and dice game, playable in the portal as a
duel against an AI opponent (experimental; an administrator can switch it off). Each player
brings a deck; the dice bag is chosen for the duel and both sides roll the same dice. Bring
the opponent's **Vitality** from 20 to 0 to win. Each side of the board has **three paths**
(left, middle, right), and a fighter on a path faces the opposing fighter on that path.

![TaleClash duel](/help/taleclash-duel.jpg)

## Modes and building decks

- **Quick** (15 cards, 12 Vitality) is a short match; **Standard** (30 cards, 20 Vitality)
  is the full duel.
- The starter decks are ready to play. In **My cards** and **My decks** you can browse the
  card library, design your own cards and decks, and import or export them as `.cardz` and
  `.deckz` files.
- On a phone, tap the info button on a hand card (or hold the card) to read its rules, and use
  the scroll button above your hand to open the Chronicle.
- The complete rules are always available in the lobby's **Rules** tab.

## A turn in short

1. **Draw** one card (hand limit 7).
2. **Refill Ember** up to the round number (max 7). Ember pays for cards and expires at the
   end of the turn.
3. **Roll** every die in the bag. Once per turn you may reroll one die for 1 Ember.
4. **Play and assign.** A die can be an attack die for a fighter, trigger an ability, pay a
   card's dice price, be given up for a sacrifice ability, or be traded for 1 Ember once per
   turn. Using a die costs no Ember — it is simply gone for this turn.
5. **Attack.** Every ready fighter that does not block attacks its path. Damage is its Might,
   plus 1 for an attack die (or 2 when the die shows 5 or more). The die adds to any attack,
   so a fighter with 0 Might still hits for 1 with one — while the die is assigned, the card
   already shows that damage in green, and the Chronicle names the parts, e.g.
   `Lantern Imp strikes player Vitality for 1 (0 Might + 1 die)`. A fighter played this round
   waits until the next round to attack (except *Swift*), but can block and use abilities at
   once. If a fighter stands opposite, it takes the hit and strikes back; an empty path passes
   the damage to the opponent's Vitality.
6. **End of turn:** seals count down and unused dice expire.

## Card kinds

| Kind | Role |
| --- | --- |
| Fighter | Stays on a path, attacks and holds the path |
| Trick | One-off effect on your turn, then goes to the discard pile |
| Seal | Stays in play and changes a fighter, a path or your side |

The die is the variable part of the game: its face decides bonus damage, ability conditions
and twin requirements. The star die has a joker face — when it rolls a star, pick any value
from 1 to 6 while assigning it.

![Card library](/help/taleclash-card-library.jpg)
