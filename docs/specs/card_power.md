# Card Power: How the Number Is Calculated

The **power** of a [Talewyrd](talewyrd_card_game.md) card says how strong it is *for its price*. 100 is the typical card of
its kind; a cheap and an expensive card can both have 100.

| Power | Shown as | Rating in the code |
| --- | --- | --- |
| below 70 | Underpowered | `WEAK` |
| 70 to 130 | Balanced | `FAIR` |
| 131 to 150 | Strong | `STRONG` |
| above 150 | Overpowered | `OVERPOWERED` |

The rating is a hint and forbids nothing. The deck check and the package import name overpowered
cards, but these stay playable.

The number appears on every card tile, in the card details, the table view of *My cards*
(sortable) and the card designer. The deck editor, *My decks* and the duel lobby show the power of
the whole deck.

## The formula

```text
power = 100 × (points used / points allowed) / typical share
```

- **Points used:** what the card can do (values, keywords, abilities).
- **Points allowed:** what its price entitles it to (Ember, dice, legendary bonus).
- **Typical share:** how much of the allowance a typical card of that kind uses.

Both point totals are rounded to two decimals, the power to a whole number, never below 0.

| Kind | Typical share | Basis |
| --- | --- | --- |
| Fighter | 0.71 | about the middle of the base set |
| Trick | 0.47 | about the middle of the base set |
| Seal | 0.35 | above the middle, because the base seals are weak for their price |

## Points allowed

| Part of the price | Points |
| --- | --- |
| Every card | 3 |
| Each Ember | +3 |
| Legendary | +1 |
| Each die of a dice price | +2 to about +4.1, see below |

Other rarities add nothing. A die counts more the rarer its required face is on a d6:
`2 + 2.5 × (1 − chance)`.

| Required die | Chance | Points per die |
| --- | --- | --- |
| any | 6/6 | 2.00 |
| 2 or more | 5/6 | 2.42 |
| 3 or more | 4/6 | 2.83 |
| 4 or more | 3/6 | 3.25 |
| 5 or more | 2/6 | 3.67 |
| 6 or more, or one exact number | 1/6 | 4.08 |

## Points used

### Values (fighters only)

Each Might is worth 1.4 points, each Endurance 1 point.

### Keywords

| Keyword | Points | Keyword | Points |
| --- | --- | --- | --- |
| Swift | 1.5 | Spark | 1.2 per level |
| Warden | 1.5 | Twin | 1.5 |
| Breakthrough | 1.0 | Thorns | 1.2 per level |
| Tough | 1.5 per level | Wall | 2.5 per level |
| Lucky | 1.5 | Sluggish | −1.5 |
| Echo | 2.0 | Ranged | 1.5 |
| Soaring | 2.5 | Skywatch | 0.7 |

Sluggish is a drawback, so it gives points back.

### Abilities

Each ability is calculated on its own, then all are added up:

```text
ability = effect × target × trigger × discard pile × condition
```

**Effect.** Points for each 1 of the amount, unless marked as flat. The sign does not matter: −2
Might counts like +2.

| Effect | Points | Effect | Points |
| --- | --- | --- | --- |
| Damage | 1.1 | Return to hand | 2.0 |
| Heal | 0.9 | Extra reroll | 1.0 flat |
| Draw a card | 2.2 | Destroy a fighter | 6.0 flat |
| Gain Ember | 1.5 | Break a seal | 1.5 flat |
| Change a die | 1.2 | Grant Thorns or Wall | as the keyword, per level |
| Change Might | 1.5 | Grant any other keyword | 1.8 flat |

**Target.**

| Target | Factor |
| --- | --- |
| All enemy fighters | 1.8 |
| All allied fighters | 1.7 |
| Opposite fighter | 0.9 |
| Random enemy fighter | 0.85 |
| Everything else | 1.0 |

**Trigger.**

| Trigger | Factor | Trigger | Factor |
| --- | --- | --- | --- |
| When played | 1.0 | When it falls | 0.8 |
| When a die is assigned | 0.9 | When a star is rolled | 0.75 |
| When attacking | 1.2 | Sacrifice 1 die | 0.75 |
| When damaged | 1.2 | Sacrifice 2 dice | 0.5 |
| When healed | 0.9 | Sacrifice 3 dice | 0.35 |
| At turn start | 1.3 | Growth ("each sacrificed die") | 1.2 |
| At turn end | 1.2 | | |

Growth is a one-die sacrifice that raises the fighter's own Might, Thorns or Wall for good. It can
take every die that is left, so it counts more than a normal sacrifice.

**Discard pile.** An amount "for every N cards" in a discard pile is multiplied by `4 / N`: the
formula assumes a pile of 4 cards.

**Condition.** Conditions make an ability cheaper; several are multiplied.

| Condition | Factor |
| --- | --- |
| Die of 2 or 3 or more | 1.0 |
| Die of 4 or more | 0.85 |
| Die of 5 or more | 0.77 |
| Die of 6 or more | 0.69 |
| Die of exactly one number | 0.55 |
| Needs a pair | 0.7 |

### Duration (seals only)

The sum of a seal's abilities is multiplied by how long it lasts:

| 1 turn | 2 turns | 3 turns | 4 turns or more | Permanent |
| --- | --- | --- | --- | --- |
| 0.85 | 1.0 | 1.15 | 1.25 | 1.3 |

## Examples from the base set

**Shield Smith** (fighter, 3 Ember, 2 Might, 4 Endurance, Tough 1, "Sacrifice 1 die: restore 2 to
all allied fighters"):

```text
allowed  3 + 3 × 3                          = 12
values   2 × 1.4 + 4 × 1                    = 6.8
Tough 1                                     = 1.5
ability  2 × 0.9 × 1.7 (all) × 0.75 (die)   = 2.295
used     6.8 + 1.5 + 2.295                  = 10.6
power    100 × 10.6 / 12 / 0.71             = 124   Balanced
```

**Fuse Runner** (fighter, 1 Ember and one die of any face, 3 Might, 2 Endurance, Swift):

```text
allowed  3 + 3 + 2                          = 8
used     3 × 1.4 + 2 × 1 + 1.5              = 7.7
power    100 × 7.7 / 8 / 0.71               = 136   Strong
```

**Wyrd Strike** (trick, 3 Ember, "When played: deal 4 damage to enemy Vitality"):

```text
allowed  3 + 3 × 3                          = 12
used     4 × 1.1                            = 4.4
power    100 × 4.4 / 12 / 0.47              = 78    Balanced
```

**Seal of Blades** (seal, 3 Ember, 3 turns, "At turn start: give an allied fighter +1 Might"):

```text
allowed  3 + 3 × 3                          = 12
used     1 × 1.5 × 1.3 (start) × 1.15 (3 turns) = 2.24
power    100 × 2.24 / 12 / 0.35             = 53    Underpowered
```

## Deck power

The power of a deck is the average power of its cards, where three copies count three times, rounded
to a whole number. Quick and standard decks are therefore comparable. In the *Balanced* match format
the powers of both decks may lie at most 10 apart; *Open* has no limit.

## What the number does not say

The formula looks at each card alone. It does not know combinations, whether a deck has enough cheap
cards, or how well a card suits a play style. It is a guide for designing cards and pairing decks,
not a prediction of who wins. The points and factors are balancing estimates.

## In the code

| What | Backend | Frontend mirror |
| --- | --- | --- |
| Points used and allowed | `backend/engine/cards/rules_text.py` (`evaluate_card_budget`) | `frontend/src/utils/cardRulesClient.ts` |
| Typical share, power, rating | `backend/engine/cards/power.py` | `frontend/src/utils/cardPower.ts` |
| Deck power | `backend/engine/cards/validation.py` (`deck_power`) | none, always the server value |
| Match formats | `backend/engine/cards/match_formats.py` | `frontend/src/composables/useDuelLobby.ts` |

Change a number in both places and in this document.
