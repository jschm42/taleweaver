# Talewyrd: enchantments (concept)

Status: **stages S1 (slots) and S2 (breaking) built, S3 open.** Rules of the game: [talewyrd_card_game.md](talewyrd_card_game.md). The decisions are in section 8.

## 1. Idea

Each side gets **three slots** beside its paths for cards that stay in play. The player lays rolled dice on such a card. When the dice it asks for are complete, its effect fires:

- three sixes: destroy an enemy fighter,
- two fives: deal 3 damage to all enemy fighters.

This gives a fourth long-term plan next to fighters, growth and discard piles: give up some attack strength now for a big effect that both players see coming. The opponent can hurry, protect itself or destroy the card.

## 2. Seals become the enchantments

Seals already stay in play, last some turns or forever, and go to the discard pile afterwards. Enchantments are therefore **not a new card kind**: seals move into the slots, and some of them can take dice. One kind means one rule to learn, and existing decks, packages and own cards keep working.

Seals need the help. The base seals use between a tenth and half of their point budget, and the four standard starter decks hold five of them together.

## 3. Rules

**Slots.** Each side has three. With all three full, a new seal replaces one the player chooses; the old one goes to the discard pile without firing.

**Charging.** A seal may have one or two *charge* abilities. Each asks for 1 to 4 dice with the conditions a dice price already knows: any face, at least N, or exactly N.

- In their own turn the player lays an unused, fitting die on the seal, also in the turn the seal is played. This costs no Ember; the die is gone for everything else in that turn.
- **Laid dice stay** until the charge is complete, over as many turns as it takes. The player still rolls the full bag next turn: the seal keeps the result, not the die.
- A star counts as the face that is asked for. The reroll works as usual before the die is laid.
- With the last die the effect fires at once. If it needs a target, the player chooses it with that die. Then the charge is empty and can be filled again.
- With two charge abilities the player chooses which one a die goes to.
- When a seal runs out, is replaced or is destroyed, its dice are lost.

**Why dice must stay.** With the default bag (2 d6, star d6) and the best use of the reroll:

| Charge | Complete in a single turn | Turns when dice stay (average) | Complete within 5 turns |
| --- | --- | --- | --- |
| 3 sixes | 1.6 % | 4.9 | 67 % |
| 3 ones | 3.1 % | 3.5 | 90 % |
| 2 sixes | 12.9 % | 3.4 | 87 % |
| 2 fives | 22.1 % | 2.4 | 98 % |
| 3 dice of 4 or more | 31.4 % | 1.9 | 100 % |

(Simulated with the player laying every fitting die.) A quick duel lasts about 6 rounds, a standard duel about 9. "Three sixes in one turn" would nearly never happen; collected, it is a goal for a whole duel. The star d6 of that bag has no six, only its star, so sixes come up less often than fives.

**Destroying.** Two new effects:

| Effect | Meaning |
| --- | --- |
| `DESTROY` | The fighter falls, whatever its Endurance, Tough, Wall or block. "When it falls" and Echo still work. It is no damage, so there is no "when damaged" reaction. |
| `BREAK_SEAL` | One seal of the opponent goes to the discard pile with its dice. The player chooses it. |

`BREAK_SEAL` must also exist on small, useful cards, or nobody plays it: without an enemy seal such a card would be dead in the hand.

## 4. Cards for the base set

First draft; values follow from the simulation.

| Card | Kind | Ember | Text |
| --- | --- | --- | --- |
| Executioner's Bell | Seal, permanent, rare | 3 | 3 sixes: destroy an enemy fighter. |
| Seal of Cinders | Seal, 4 turns | 3 | 2 fives: deal 3 damage to all enemy fighters. |
| Beggar's Shrine | Seal, permanent | 1 | 3 ones: draw 2 cards. A use for bad rolls. |
| Twin Altar | Seal, 5 turns, rare | 2 | 2 dice of 4 or more: restore 2 to all allied fighters. 2 dice of any face: gain 1 Ember. |
| Wax Thief | Fighter 2/3 | 2 | When played: break an enemy seal. |
| Unmake | Trick | 1 | Break an enemy seal. Draw 1 card. |
| Last Toll | Trick, rare | 3 and a die of 5 or more | Destroy an enemy fighter. Added in S2, so that `DESTROY` has a card before charging exists. |

## 5. Board

The slots form **a column right of the paths**, so the portrait stays free and a slot is tall enough for its sockets.

```
 wide board (from about 900 px)                narrow board (768 px)
+----------+---+------+------+------+----+    +--------+---------------+---+
| portrait | d |      |      |      |seal|    |portrait| name, Vitality|[s]|
|          | i | left |middle|right |seal|    |        |---------------|[s]|
| status   | c |      |      |      | +  |    |        | dice          |[+]|
+----------+---+------+------+------+----+    +--------+---------------+---+
```

- A slot shows the card picture, the turns left and one socket per die: an empty socket carries the wanted face (`6`, `4+`), a filled one the die. Seals without charge show picture and turns only. Empty slots are faint outlines.
- Wide: 48 to 88 px wide, each slot almost a third of a fighter card tall. Narrow: about 34 x 34 px with a number such as `2/3` instead of sockets. There is no text line for seals, which gives narrow boards a little more height.
- Laying a die works like an attack: click a die, every slot and fighter that can take it glows, click the slot. With two fitting charges the bar below the board asks which one. The last die asks for the target the same way as a trick does.
- Hover shows the card with its charge ("Charged: 2 of 3 sixes"), a click on the opponent's seal shows its details. Firing gets an effect line from the slot to its target.
- The opponent's charge is always visible. A complete charge must never come as a surprise.

## 6. Engine

- **Ability block:** trigger `ON_CHARGED` with `charge: {"count": 3, "die_exact": 6}`, the same shape as `dice_price`. Only seals may have it; checks for own, generated and imported cards as for `ON_SACRIFICE`.
- **State:** `SealInstance.charges` (ability index to laid values). `MAX_SEALS = 3`. Running duels with more seals keep them; every further seal replaces one.
- **Moves:** `charge_seal` (die, seal, ability, target with the last die); `play_card` gets `replace_uid` when the slots are full. Both are listed in `legal_actions`, as every move.
- **Targets:** `BREAK_SEAL` aims at a seal, not at a path, so `targeting.py` and `useDuelMove.ts` need a second kind of target.
- **AI:** it looks one move ahead and would never lay a first die, because nothing happens yet. The score needs a value for a started charge: worth of the effect times the share of dice laid, less when the seal runs out soon. The same value tells it which enemy seal to break.
- **Budget:** a charge weighs on the point budget by its expected number of firings in a duel, taken from the table above.
- **Where it goes:** own modules (`seals.py`, `charging.py`, `base_set_seals.py`); `effects.py` and `runner.py` are near their size limit, so the seal code moved out of `runner.py` in S1.
- **Also affected:** rules text (Python and its TypeScript mirror), glossary, card editor, AI card generator, package hashes (unset fields stay out), card linter, card creator skill, specs.

## 7. Stages

Each stage can be played and is simulated against all starter decks (aim: 42 to 58 %) before the next one starts.

1. **S1 Slots (M), built.** Three slots with the existing seals on the board, replacing when full. No new effects.
2. **S2 Breaking (S), built.** `DESTROY`, `BREAK_SEAL`, choosing a seal as the target, Wax Thief and Unmake. Comes before charging, so that there is an answer from the first day.
3. **S3 Charging (L).** Laying dice, AI, card editor and generator, the four charge seals, new starter decks.

Main risk: balance. A strong seal that fires twice decides a duel, and a seal that never fires is a wasted card. If `DESTROY` proves too strong, the first lever is one firing per seal, the second a higher Ember price.

Left out at first: charges on fighters, charges that ask for a sum or a pair, seals on the opponent's side, dice that the opponent may take away.

## 8. Decisions (Dec 2026)

- Laid dice stay on a seal over several turns, until its charge is complete.
- Seals take over the role; there is no separate card kind.
- A seal can fire again until it runs out. Should that prove too strong, it is limited to one firing.
- Players keep reading *Seal*; "enchantment" is only the name of this concept.
