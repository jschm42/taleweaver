---
name: taleweaver-card-creator
description: Design new Talewyrd cards and decks, or assemble decks from existing cards, as one JSON source that is checked, play-tested against the starter decks, packed as .cardz/.deckz and optionally installed on a TaleWeaver server with artwork. Use when the user wants new cards, a card set, a themed deck, a deck built from base cards, or a package for a card repository. Not for changing the starter decks or base set in the engine code.
---

# TaleWeaver Card Creator

Writes Talewyrd cards and decks into one **JSON source file** and turns it into `.deckz` / `.cardz`
packages with [scripts/card_workshop.py](../../../scripts/card_workshop.py). All commands except
`install` work offline. Run them from the repo root with `poetry run python scripts/card_workshop.py`.

Start from [example.json](example.json), a complete source with three own cards and one deck. Rules of
the game: [talewyrd_card_game.md](../../../docs/specs/talewyrd_card_game.md), section 1. Package format:
[card_library.md](../../../docs/specs/card_library.md).

## Workflow

1. **Settle the brief.** Theme, number of own cards, decks, variant (`quick` or `standard`), play
   style. Take sensible defaults for what the user left open and name them; do not ask about details.
   Assembling a deck from base cards only needs no own cards: leave `cards` empty.
2. **Look at what exists**, so new cards are not copies of base cards:
   ```bash
   poetry run python scripts/card_workshop.py catalog --kind FIGHTER --max-cost 3
   poetry run python scripts/card_workshop.py catalog --search "draw"
   ```
3. **Write the source** to the scratchpad, or to a folder the user names.
4. **Check** until there are no errors, and no warning you cannot justify:
   ```bash
   poetry run python scripts/card_workshop.py check <source.json>
   ```
5. **Play-test** every deck. The AI plays it against each starter deck of the variant:
   ```bash
   poetry run python scripts/card_workshop.py simulate <source.json> --games 20
   ```
   Aim for **42 to 58 %** overall. Change one or two cards at a time and simulate again. With 20 games
   per opponent the result still moves by several points; confirm the final list with `--games 60`.
6. **Show the user** the cards (name, values, rules text) and deck lists with the win rates.
7. **Pack.** Writes one `.deckz` per deck, or one `.cardz` with all own cards when there is no deck
   (`--cards-only` forces it):
   ```bash
   poetry run python scripts/card_workshop.py pack <source.json> --output <folder>
   ```
   The first run adds an `origin_id` to every entry of the source. Keep them: they make a later
   version update installed cards instead of adding copies. Raise `package.release` for an update, and `version` of every changed card.
8. **Deliver** in the way the user wants:
   - The user imports the file in **My decks** / **My cards** → Import.
   - `install` on a server, see below.
   - A card repository: `scripts/build_card_library.py unpack <repo> <file>`, then `check --strict`.
     Show the content to the user before you push anything to a public repository.

## Source format

Unknown keys are errors, so typos do not disappear.

**`package`**: `title` (required), `description`, `release`, `author`, `copyright`, `license`,
`license_url`, `language`, `age_rating` (`0`, `6`, `12`, `16`, `18`), `content_warnings`, `cover`
(card pack only). Its credits are the default for every card.

**`cards[]`**, own cards only:

| Key | Values |
| --- | --- |
| `id` | `[A-Z0-9_]`, not the id of a base card. |
| `name`, `flavor`, `set_id` | Free text. Flavor is one sentence. |
| `kind` | `FIGHTER`, `TRICK` (one-off), `SEAL` (stays for `duration` turns; without it permanent). Each side has three seal slots; a fourth seal replaces one, so few permanent seals per deck. |
| `cost` | 0 to 7 Ember. |
| `dice_price` | Optional rolled dice on top: `{"count": 1-3}`, with `matching: true` (for 2 or 3 identical faces, stars wild), `die_min` (2 to 6) or `die_exact` (1 to 6) for certain faces, e.g. `{"count": 2, "matching": true}` or `{"count": 2, "die_exact": 6}`. |
| `might`, `endurance` | Fighters only, endurance at least 1. |
| `keywords` | Fighters only: `SWIFT`, `WARDEN`, `BREAKTHROUGH`, `TOUGH:N`, `LUCKY`, `ECHO`, `SPARK:N`, `TWIN`, `SLUGGISH`, `THORNS:N`, `WALL:N`, `RANGED`, `SOARING`, `SKYWATCH`. |
| `abilities` | At most 5 building blocks, see below. One or two read best. |
| `rarity` | `COMMON`, `UNCOMMON`, `RARE`, `LEGENDARY`. |
| `image_prompt` | English, for a vertical 2:3 picture. 24 to 38 words: one vivid motif with clear framing/action, a varied fitting setting (not generic towers/hills) with one or two large shapes, and a specific light/color mood. No names, game terms, crowds or lists of gear; low-cost image models get confused by detail. |
| `image` | Optional picture (PNG, JPEG, WEBP) next to the source file. |

`rules_text` is never written by hand; the engine renders it from the blocks.

**`decks[]`**: `name`, `description`, `variant`, `play_style` (`aggressive`, `cautious`, `playful`; only
used by the simulation), `image_style`, `cover` (picture) or `cover_card` (own card of the deck), and
`cards` as `{"CARD_ID": count}` with own and base cards.
Base cards have no artwork on a fresh server. A deck exported from *My decks* carries the pictures its
owner gave them; a file packed by the workshop does not.

Deck rules: 15 cards for `quick`, 30 for `standard`, at most 2 copies of a card (cards with the same rules count as one), at most 1 legendary.
Decks carry **no dice**; those are chosen per duel and are the same for both sides.

### Ability blocks

`{"trigger", "effect", "target", "amount"}` plus optional `die_min` / `die_exact`, `pair`,
`keyword` (for `GRANT_KEYWORD`), `dice_cost` (for `ON_SACRIFICE`) and `per_discard`
(`{"pile": "OWN" | "ENEMY", "cards": 1-5}`, for `DAMAGE`, `HEAL`, `DRAW`, `EMBER` and `MIGHT_MOD`): the
amount counts once for every set of `cards` cards in that discard pile when the effect fires.

| Trigger | Works on | Notes |
| --- | --- | --- |
| `ON_PLAY` | all | The only trigger of a trick. |
| `ON_TURN_START`, `ON_TURN_END`, `ON_STAR_ROLLED` | fighter, seal | Stars need a star die in the duel (the default set has one). |
| `ON_DIE_ASSIGNED` | fighter | Costs the player the die, no Ember. Add `die_min` or `die_exact`. |
| `ON_ATTACK`, `ON_FALL` | fighter | |
| `ON_DAMAGED`, `ON_HEALED` | fighter | Reactions, once per round each. Only when it survives the damage, or really regains lost endurance. |
| `ON_SACRIFICE` | fighter | `dice_cost` 1 to 3, no die condition, no `DIE_MOD`. 1 die = useful, 2 = strong, 3 = game-changing. Once per round, except for growth, see below. |

| Effect | Targets with an effect |
| --- | --- |
| `DAMAGE` | one fighter, `ALL_ENEMY_FIGHTERS`, `ENEMY_VITALITY`, `SELF_VITALITY` |
| `HEAL` | one fighter, `ALL_ALLY_FIGHTERS`, `SELF_VITALITY` |
| `MIGHT_MOD` | one fighter, `ALL_ALLY_FIGHTERS` |
| `GRANT_KEYWORD`, `RETURN_TO_HAND` | one fighter |
| `DESTROY` | one fighter; it falls whatever protects it. Only for rare, expensive cards, best with a `dice_price`. |
| `BREAK_SEAL` | `ENEMY_SEAL`. Often there is none, so give the card a second use (a body, a drawn card). |
| `DRAW`, `EMBER`, `REROLL` | The target is ignored; write `SELF_VITALITY`. |
| `DIE_MOD` | `ASSIGNED_DIE` |

*One fighter* is `SELF`, `ALLY_FIGHTER`, `ENEMY_FIGHTER`, `OPPOSITE_FIGHTER` or
`RANDOM_ENEMY_FIGHTER`. Tricks and seals have no position, so `SELF` and `OPPOSITE_FIGHTER` do nothing
there. `check` reports every block that can never have an effect.

## Design advice

- **Cost and power:** the budget is `3 + 3 × cost` (+1 for legendaries, +2 to 4 per die of a `dice_price`, more for
  rare faces). Power 100 is the typical card: a fighter that uses 71 % of its budget, a trick 47 %, a seal 35 %.
  Aim for 80 to 120; above 150 a card counts as overpowered. `catalog` lists the power of the base cards, and
  `check` compares each card with the base cards of its kind. A deck's power is the average of its cards;
  *Balanced* matches allow a gap of 10.
- **Endurance is easily too high.** Base fighters have about 2 to 3 at cost 1, 3 to 4 at cost 2 or 3 and 4 to 6 at
  cost 4 or 5, less with `TOUGH`, `WALL` or `WARDEN`. More makes duels stall behind walls.
- **One idea per card.** A name, one hook, values that fit. Give a set a shared mechanic (two or three
  cards that feed each other), not one of everything.
- **Might counts every turn.** A ready fighter attacks without a die, so each point of Might is damage per
  round; high Might on cheap cards decides duels. `SLUGGISH` (attacks only with a die) is the drawback
  for big bodies and gives budget back. Fighters may block instead of attacking, also in the round they
  are played (the next attack deals 2 less), which favours high Endurance and `WARDEN`.
- **Fighters that meet hurt each other.** The attacked fighter strikes back with its Might at the same
  moment, so both may fall. High Might with low Endurance trades itself away. `RANGED` attacks without
  the strike back; `SOARING` passes over fighters and hits Vitality unless a fighter with `SOARING` or
  `SKYWATCH` stops it, so keep its Might low and give a set an answer to it.
- **Growth:** `ON_SACRIFICE` with `dice_cost` 1, target `SELF` and `MIGHT_MOD` or `GRANT_KEYWORD`
  `THORNS:N` / `WALL:N` takes any number of dice per round and keeps the bonus. Use an amount of 1 and
  leave the fighter a little weak at the start. `WALL` (every hit deals N less, at least 1 gets through)
  is worth much more than `TOUGH` (first hit of a round only); more than 2 on the card is too much.
- **Reactions:** a fighter with `ON_DAMAGED` needs high `endurance` to live through the hits, and its
  opponent may simply ignore it; `WARDEN` or a cheap way to hurt it yourself helps. `ON_HEALED` is dead
  without healing, and `EMBER` from a reaction is mostly lost, because damage comes in the opponent's turn
  and Ember starts anew with yours. Put at least three healing cards for fighters in a deck with `ON_HEALED`.
- **Discard pile:** use amount 1 with `per_discard`, and 1 to 3 cards per step. A pile holds about 4 cards
  in the middle of a duel, up to 10 late; early on the effect does nothing, so the card needs a body or a
  low price. Pair it with cheap tricks and fighters that fall soon. A trick does not count itself.
- **Dice are a second currency.** Each die strengthens an attack (+1 damage, +2 with 5 or more), fires an ability, pays for a
  sacrifice or becomes 1 Ember (one die per turn), and does only one of these. Sacrifices compete with attacks, so their
  effect must be worth the attacks the player gives up.
- **Dice price:** for cards that should feel strong. The default bag has three dice: two certain faces come up in
  about one turn of ten, three in about one of a hundred. Put one or two such cards in a deck at most.
  One die of any face is always payable and already worth an attack.
- **Deck shape:** about 60 to 70 % fighters, because an empty path lets every hit through. Most cards
  cost 1 to 3; in `quick` at most two cost 5 or more. Include a way to remove a fighter.
- **Original content only.** No names, texts, terms or pictures from other card games, and no real
  people. Card texts are in English unless the user asks for another language (then set `language`).
- **Image prompts** describe subject, action, setting, light and framing. No text, numbers, borders or
  card frames, and no style words: the image style comes from the server's catalog.

## Install on a server

Needs a running server with Talewyrd enabled and `TW_API_URL`, `TW_USERNAME` and `TW_PASSWORD` (or
`TW_TOKEN`) in the environment or `.env`. It changes the account of that user, so do it only when the
user asked for it.

```bash
# Preview: what would be added, updated or kept
poetry run python scripts/card_workshop.py install <file.deckz>

# Import, then draw the missing artwork of the own cards
poetry run python scripts/card_workshop.py install <file.deckz> --confirm --art simple --art-style "Dark Fantasy"
```

`--art` uses the server's image model and may cost money per picture: say how many pictures it will be
before you start it. Never replace it with another image generator. Say also that pictures drawn after
the install are personal: only that player sees them, updates keep working, and an export leaves them out.
Pictures that belong to the package must be named as `image` in the source before packing. The player
can also make an own copy of the cards in the app, which exports its pictures.
