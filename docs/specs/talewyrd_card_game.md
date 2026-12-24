# TaleClash: Card and Dice Game

> Formerly **Talewyrd**; internal identifiers (`talewyrd_enabled`, `TalewyrdPackage`, module paths) stay unchanged for compatibility.

Status: **K1 (rules core), K2 (portal duel with PixiJS arena, My cards, manual My decks, experimental toggle) and K3 single-card designer/AI generator plus card art generation and `.cardz`/`.deckz` import/export implemented**; remaining K3 (deck generation) and K4 to K6 planned. A side project; it is not part of [ROADMAP.md](../../ROADMAP.md). The out-of-game stages (K1 to K3) ship as an **experimental** feature (on by default; can be disabled under Admin console → Experimental).

TaleClash is TaleWeaver's own collectible card and dice game. Players build decks by hand or generate them (with card art in a chosen image style), and later play them against NPCs inside adventures. The first playable stage is a duel in the portal, outside any adventure.

- **Core idea:** the card gives the base values and abilities, the die gives the variable part. Dice are also the action budget of a turn.
- **Original game:** TaleClash takes no names, card texts, terms, symbols or designs from existing trading card games. Resources, card kinds, keywords and the board (three paths instead of free attacks) are its own.
- **Deterministic:** rules, effects and the AI opponent run in the engine without an LLM. The LLM only writes card ideas, opponent lines and, in adventures, the narration after a match. As an option for a duel, it may also choose between turns the AI has worked out ("Opponent plays in character", section 6); it never makes up a move.
- **Name:** TaleClash (renamed from Talewyrd). A proper trademark check is still open.

## 1. Rules (draft)

Two players each bring a deck; the dice are chosen per duel and are the same for both. Whoever brings the opponent's **Vitality** from 20 to 0 wins. Each side of the board has **three paths** (left, middle, right); a card on a path always fights the opposite path.

### Resources

- **Ember:** at the start of your turn you get Ember equal to the round number, at most 7. Ember pays for cards and expires at the end of the turn.
- **Dice bag:** 3 to 5 dice, chosen for the duel in the lobby. Both sides roll the same bag, so the dice favor nobody; decks carry no dice. Ready-made sets: Classic (2 d6 + star d6, the default, so cards that react to stars work) and Plain (3 d6); single dice can be added and removed (`engine/cards/dice_sets.py`, `DuelDicePicker.vue`, `dice` in `POST /api/duels`). Each die is rolled once per turn and then assigned to one task.
- **Dice variants:** all dice are six-sided, because the die conditions of the cards are made for faces 1 to 6: the standard d6, the weighted d6 (`2,3,4,5,6,6`) and the star d6. The star d6 has a **star face (joker)**: when rolled, the player picks any value from 1 to 6 while assigning it. A star therefore meets every die condition and can complete a twin. Cards may also react to stars (trigger "star rolled").

### Card kinds

| Kind | What it does | Values |
| --- | --- | --- |
| Fighter | Stays on a path, attacks and holds the path | Cost, Might (base damage), Endurance (hit points) |
| Trick | One-off effect on your own turn, then to the discard pile | Cost, effect |
| Seal | Stays in play and changes a fighter, a path or your side | Cost, duration (turns or permanent), effect |
| Counter | Only from K6: placed face down, fires on a condition during the opponent's turn | Cost, trigger, effect |

### Who goes first

Both sides roll a d6 for it (`engine/cards/roll_off.py`); the higher roll goes first, a tie is rolled again. The board shows the throws in the dice trays of both sides before the first turn (log event `roll_off`). Striking first is an advantage, so the side that goes second starts with extra cards in hand (2, `SECOND_SIDE_CARDS`) and gets 1 extra Ember in its first turn (`SECOND_SIDE_EMBER`). When the opponent goes first, the board plays its whole first turn after the roll-off (`utils/duelOpening.ts`).

### Turn sequence

1. **Draw:** draw one card (hand limit 7).
2. **Refill Ember.**
3. **Roll:** roll every die in the bag. Once per turn one die may be rerolled for 1 Ember.
4. **Play and assign:** play cards and assign dice. A die can (a) serve a fighter as its attack die, (b) fire an ability with a die condition (e.g. "on 5 or more"), (c) be given up for a sacrifice ability, (d) pay the dice price of a card or (e) be traded for 1 Ember, once per turn (`MAX_EMBER_TRADES`). Using a die costs no Ember; its price is that it is gone for everything else.
5. **Attack:** every ready fighter that does not block attacks its path, with or without a die. Damage = Might; an attack die adds 1, or 2 when it shows 5 or more (`HIGH_ATTACK_ROLL`). The die adds to any attack, so a 0-Might fighter (Lantern Imp, Pebble Guard) hits for 1 with one; the log names the parts whenever a die was used, so the sum stays visible: `Lantern Imp strikes player Vitality for 1 (0 Might + 1 die).` A fighter is ready from the round after it was played (*Swift*: at once). Only the attack waits: blocking and abilities, sacrifices included, work in the round a fighter is played. Abilities still look at the full roll. If a fighter stands opposite, it takes the hit and strikes back (see "Strike back"); if the path is empty, the opponent's Vitality does.
6. **End of turn:** seals count down, unused dice expire.

Every die is a real choice: strengthen an attack, fire an ability, sacrifice it, pay for a card or save Ember. *Sluggish* fighters do not attack without a die.

### Strike back

Fighters that meet hurt each other at the same moment (`engine/cards/attacks.py`): the attacker deals its attack damage, the attacked fighter deals its Might. Both take their damage first and fall afterwards, so both may be destroyed, and a fighter that falls still strikes back. Dice only help the attacker. A blocking fighter and a Warden that intercepts strike back as well; Tough and Wall of the attacker soften the hit. Thorns come on top, after the strike back. Since ready fighters attack on their own, blocking is also the way to hold a fighter back from an attack it would not survive; the AI does the same. The board plays both hits together.

*Ranged* fighters attack without being struck back. *Soaring* fighters pass over the fighter opposite and hit Vitality; only a fighter with Soaring or *Skywatch* stops them, opposite or as a Warden beside the path. Base cards (`base_set_evasion.py`): Hedge Slinger and Quarry Archer (Ranged), Paper Kestrel and Bell Heron (Soaring), Belfry Watcher and Rooftop Netter (Skywatch) and the trick Borrowed Wings (Soaring for an ally).

### Blocking

Instead of attacking, a fighter without an attack die may block, also in the round it was played (`engine/cards/stance.py`). The next attack that hits it before its side's next turn deals 2 less damage (`BLOCK_REDUCTION`); that attack uses the block up. Effects (tricks, abilities, sacrifices) pass it. A *Warden* also blocks what it intercepts, and *Tough X* and *Wall X* are taken off as well (in this order: block, Tough, Wall). The player can take a block back until the turn ends. The simulation preferred 2 to 3: with 3 the AI blocked so often that duels became about one round longer and Bastion won two thirds of them.

### Seal slots

Each side has three slots for seals (`MAX_SEALS`, `engine/cards/seals.py`). When all three are taken, a new seal replaces one of them: the player chooses which, and the old one goes to the discard pile without firing. The server lists one legal move per seal that can give way (`replace_uid`). The AI only gives up a seal that ends with the current turn anyway. Seals count down at the end of their owner's turn. Duels that were saved with more than three seals keep them, but every further seal replaces one.

### Destroying and breaking

- **Destroy** (`DESTROY`): one fighter falls, whatever its Endurance, Tough, Wall or block. It is no damage, so there is no "when damaged" reaction; "when it falls" and Echo still work. It never hits all fighters at once.
- **Break a seal** (`BREAK_SEAL`, target `ENEMY_SEAL`, `engine/cards/seal_breaking.py`): one enemy seal goes to the discard pile without firing. The player clicks the seal (one legal move per seal, `target_seal`). When the effect fires without a move of the player (attack, fall, start of turn), it takes the seal that lasts longest. Without an enemy seal nothing happens, and the card can still be played.

A card may do both; then the player chooses the seal first and the fighter second. Base cards (`base_set_breaking.py`): Wax Thief, Unmake and Last Toll.

### Choosing targets

An effect on "an enemy fighter" or "an allied fighter" hits the fighter the player chooses; a fighter that is just being played counts as an ally. This holds for effects when a card is played, die abilities, sacrifices and seals. The server lists one legal move per possible target (`target_side`, `target_path`, `engine/cards/targeting.py`). Effects that fire without a move of the player (attack, fall, start of turn) take the fighter on the opposite path, or the first one when that path is empty.

### Dice price

Strong cards may cost rolled dice on top of their Ember (`dice_price`): `count` 1 to 3 dice, of any faces, of at least `die_min`, or of exactly `die_exact` (e.g. two sixes or three ones). A star counts as whatever the price asks for. The dice are spent like any others, so they are missing for attacks. The price is the first sentence of the rules text and adds points to the card's budget: 2 per die, up to about 4 for a rare face. The server names every die that could pay (`dice_options`) and picks the weakest (`dice`); the player may choose others.

### Sacrificing dice

Some fighters have an ability that costs **1 to 3 dice** instead of Ember (`trigger: ON_SACRIFICE`, `dice_cost`). Any unused dice will do, whatever they show, so bad rolls keep a use. Each fighter takes at most one sacrifice per round, also in the round it was played; *Twin* does not double it. The dice are gone for attacks and trades. Rough scale: 1 die = useful, 2 dice = strong, 3 dice = game-changing. Only fighters can have such an ability, and its effect cannot change a die.

### Growing fighters

A sacrifice ability that takes **1 die** and gives only its own fighter Thorns, Wall or Might is *growth* (`engine/cards/growth.py`, rules text "Each sacrificed die: +1 Wall."). It is not bound to one sacrifice per round: every unused die may go in, one after the other, and it does not use up the fighter's sacrifice of the round. The bonus stays until the fighter leaves its path; *Echo* brings it back without. Thorns and Wall add up, also when a trick grants them. There is no Might keyword, because Might already is a number on the card. Base cards: Bramble Ward (Thorns), Mortar Golem (Wall), Pip Eater (Might) and the trick Crown of Briars (Thorns 2 for an ally), `base_set_growth.py`.

### Effects that count a discard pile

The amount of damage, healing, card draw, Ember or a Might bonus can depend on a discard pile (`per_discard: {"pile": "OWN", "cards": 2}`, `engine/cards/discard_scaling.py`): it counts once for every full set of `cards` (1 to 5) cards in the own or the opponent's (`ENEMY`) pile, rules text "... for every 2 cards in your discard pile". The pile is read when the effect fires and the result stays as it is, so a fighter does not grow with the pile afterwards. Played tricks, fallen fighters and expired seals go to the pile; a trick lands there only after its own effect and does not count itself. With too few cards nothing happens. The point budget assumes a pile of 4 cards. Such an ability never counts as growth. Base cards (`base_set_discard.py`): Grave Tender and Ossuary Giant (Might from the own pile), Carrion Crow (damage from the opponent's pile) and the trick Last Rites.

### Reactions

Fighters can react with an ability when they are **damaged** (`ON_DAMAGED`) or **healed** (`ON_HEALED`), `engine/cards/reactions.py`. Any source counts: attacks, tricks, thorns, effects of other fighters. The damage must get through (Tough may stop it) and the fighter must survive it; a fighter that falls only has its `ON_FALL` ability. Healing counts only when the fighter really regains lost Endurance. Each of the two triggers fires at most **once per round** and fighter, so two fighters cannot keep each other going; the rules text says so ("When damaged (once per round): ..."). The reaction comes directly after the damage or healing, before the thorns of an attack. Base cards (`base_set_reactions.py`): Scarred Veteran (Might), Hearth Tortoise (own Vitality), Hornet Hermit (damage to all enemy fighters), Choir Novice (card draw), Sunlit Abbess (Might for all allies) and the healing trick Camp Broth.

### Keywords (starter set)

| Keyword | Effect |
| --- | --- |
| Swift | May attack in the turn it is played |
| Warden | Also intercepts attacks on adjacent empty paths |
| Breakthrough | Excess damage hits Vitality |
| Tough X | The first hit each round is reduced by X |
| Wall X | Every hit deals X less damage, but at least 1 gets through |
| Thorns X | Every fighter that attacks this one takes X damage, also when this one falls |
| Lucky | The attack die adds 1 more damage |
| Sluggish | Attacks only with a die; a drawback that makes room for higher values |
| Echo | Returns to the hand the first time it falls |
| Spark X | Deals X damage to a target when played |
| Twin | Works twice when two dice show the same value |
| Ranged | Attacks without being struck back; Thorns still hurt it |
| Soaring | Attacks over fighters straight at Vitality; only Soaring or Skywatch stops it |
| Skywatch | Stops Soaring fighters |

### Deck rules and variants

- **Standard deck:** 30 cards, at most 2 copies of a card (own copies with the same rules count as the same card), at most 1 legendary. Vitality 20.
- **Quick match:** 15 cards, Vitality 12. For short matches; the default against NPCs.
- **Empty deck:** a player who cannot draw loses 2 Vitality per missing card.

### Power of cards and decks

- **Card power** (`engine/cards/power.py`) says how strong a card is for its price; **100** is the typical card of its kind. What the card can do is divided by what its price allows; [Card Power](card_power.md) has the full formula, every point value and worked examples. Below 70 a card is *underpowered*, above 130 *strong*, above 150 *overpowered*. Overpowered cards stay playable, but the deck check and the import name them.
- **Deck power** is the average power of the deck's cards, so quick and standard decks compare alike.
- The formula looks at each card alone. It knows nothing of combinations or a poor cost curve, so it is a guide and no win rate.
- **Match formats** (`engine/cards/match_formats.py`, `match_format` in `POST /api/duels`): *Open* lets any two decks meet; in *Balanced* the deck powers may lie at most 10 apart. The lobby says why two decks do not fit, the server refuses them with 400, and a random opponent draws only from starter decks that fit.
- The frontend mirrors the formula for live previews (`utils/cardRulesClient.ts`, `utils/cardPower.ts`). The number is shown on every card tile and in the card details, the designer, the table view (sortable), the deck editor, "My decks" and the lobby (`PowerBadge.vue`).

## 2. Cards, dice and item types

### Card definition

```json
{
  "id": "EMBER_FOX",
  "set_id": "HARBOR_TOWN",
  "name": "Ember Fox",
  "kind": "FIGHTER",
  "cost": 2,
  "dice_price": null,
  "might": 1,
  "endurance": 3,
  "keywords": ["SWIFT"],
  "abilities": [
    {"trigger": "ON_DIE_ASSIGNED", "die_min": 5, "effect": "DAMAGE", "target": "ENEMY_FIGHTER", "amount": 2}
  ],
  "rules_text": "Swift. With a die of 5 or more: deal 2 damage to an enemy fighter.",
  "flavor": "Where it runs, the alley smells of smoke.",
  "rarity": "UNCOMMON",
  "author": "Player Name",
  "copyright": "© 2026 Player Name",
  "license": "CC BY 4.0",
  "license_url": "https://creativecommons.org/licenses/by/4.0/",
  "version": "1.0",
  "image_url": "...",
  "image_prompt": "..."
}
```

- **Effects are fixed building blocks:** `trigger` (played, die assigned, attack, falls, damaged, healed, turn start, turn end, star rolled, dice sacrificed), `effect` (damage, heal, draw, Ember, reroll, die +/-, Might +/-, grant keyword, return to hand, destroy, break a seal), `target`, `amount`, optional die condition (`die_min`, `die_exact`, `pair`), `dice_cost` for sacrifices, `per_discard` for amounts that count a discard pile. `dice_price` (`{"count": 2, "die_exact": 6}`) belongs to the card, not to a block. No free Python, so cards stay safe, checkable, scorable by the AI and easy to generate. Per-card scripts (sandboxed like `tw`) come in K6 at the earliest.
- **Rules text** is built from the blocks and translated; authors only write name and flavor freely.
- **Card sets:** definitions live in sets. A server base set ("Talewyrd Core") gives a starting pool and starter decks; players have their own cards in "My cards" (optionally grouped into sets); adventures get their own sets later (`AdventureTemplate.card_sets`, JSON like `cutscenes`).

### New item types (K4, in adventures)

| Item type | Meaning | Main fields (`metadata_json`) |
| --- | --- | --- |
| `CARD` | One card | `card_id` (points to the definition), optional `foil` (looks only) |
| `CARD_PACK` | A pack that turns into cards when opened | `set_id`, `count`, `rarity_weights`, optional fixed `card_ids` |
| `DIE` | A die for the dice bag | `sides` (6), `faces` (values, e.g. `[2,3,4,5,6,6]`, star faces allowed) |

- Card and dice items are ordinary world items: they lie in scenes, containers and NPC inventories, drop as loot (`turn/combat/loot.py`) and move through the `ItemMover`.
- The inventory groups card items in a **card binder** (one row per definition with a count), so 40 cards do not flood it. Opening a `CARD_PACK` turns it into `CARD` items (like `tw.objects.clone()`); the random draw from the set is stored in the session.
- The player starts with a starter deck (from the adventure or the base set) and 3 d6.
- The collection belongs to the session and is part of every checkpoint. **Cards collected in an adventure stay in the session**; they never move into the personal library.

## 3. Deck building: library, generation, art, export

### Workbench page "My cards" (K2, K3)

Next to "My decks" there is a card manager for **every card** the player can use: the base set (read only) and their own cards. Decks are built from this collection; the same card may sit in any number of decks.

- **Grid and details:** card tiles in three sizes or a sortable table; a click opens the card large with all values, effects and the decks that use it.
- **Filters:** text search (name, rules text), kind, Ember cost, rarity, keyword, die condition, set, image style, origin (base set, own, generated, imported), usage (in a deck, unused). Filters and view are kept in the browser.
- **Duplicate:** turns any card, base set cards included, into an own copy with a new id that can then be changed freely (values, effects, art). The copy keeps the artwork and names its source ("Based on Harbor Lantern v1.2 by Jane").
- **Originals:** core and installed cards and installed decks are read-only; "Make an own copy" is the way to a variant. An original without artwork may get a personal picture ("Change picture", `PUT /api/cards/{card_id}/artwork`) that is not exported with the card; pictures of core cards travel with the player's own decks. Badges tell *Core card*, *Original*, *Based on …*, *Modified* and *Released* apart (`utils/cardProvenance.ts`). Rules for copies, artwork and exported versions: [card_library.md](card_library.md), "Originals and copies".
- **Edit from a deck:** the pencil in the deck list of the deck editor opens the same designer. For an original with artwork, or with "Make an own copy", it asks first and puts the copy into the deck in place of the original (`composables/useDeckCardEditor.ts`); the deck itself is saved as usual. An installed deck shows its cards read-only.
- **Generate and design a single card:** open the single-card designer dialog from **My cards** ("New card", "Edit", or "Duplicate") with a live preview, rules text and power next to five tabs: *Basics* (name, kind, rarity, values, flavor), *Abilities* (keywords, effect blocks), *Artwork*, *Credits* (author, version, copyright, license, set, id) and *AI draft* (the small model drafts name, stats, blocks and an illustration prompt from a description, kind, cost range and rarity; idea helper as for decks). Closing with unsaved changes asks first.
- **Artwork generator:** the *Artwork* tab writes an image prompt from the card or simplifies the given one (small model; one motif, a fitting setting with one or two large shapes behind it, one light mood, at most 40 words, because low-cost image models lose track of long prompts, `engine/cards/art_prompts.py`; deck covers, arena backgrounds and the AI card draft follow the same rules), and draws 2:3 images in a chosen style with the simple or advanced image model, also for a card that is not saved yet. Every image is a **draft** (`data/decks/<user_id>/drafts/`, `POST /api/cards/art/{suggest-prompt,draft,discard}`, `cards_art_draft_api.py`); the author picks one, and only saving the card (`art_draft_url`) keeps it and replaces the old artwork. Other drafts are deleted, left-over ones after a day.
- **Default credits:** new cards and copies of base set cards start with the copyright notice and license from the player's profile (`User.game_settings["content_credits"]`, `backend/core/content_credits.py`). Newly generated adventures use the same defaults.
- **Edit and delete:** saving a card that sits in decks shows "used in N decks" and re-checks those decks. Deleting asks first and removes the card from every deck.
- **Import and export:** a single card, a selection or a whole set as `.cardz`, with a preview before anything is added ([card_library.md](card_library.md)).
- **Browse library:** decks and card packs from the card sources of the server, with search, filters, details and install ([card_library.md](card_library.md#5-browser)).
- **Add to decks:** straight from the card view into one or more decks, with the deck rule check.
- **Technical:** table `user_cards` (one row per own card definition, optional set label); routes under `/api/cards` with an owner check; page `CardCollectionView.vue`.

### Workbench page "My decks" (K2, K3)

- New table `user_card_decks` (deck JSON, owner, style, card ids with counts; the cards themselves live in "My cards"), routes under `/api/decks` with an owner check like `user_character_access.py`.
- **Manual:** drag cards from the base set and own sets into a deck, live deck rule check, cost curve (cards per Ember cost) and kind distribution as small charts.
- **Own cards (K3):** created in "My cards" with a form for kind, cost, values and effect blocks; the power value (see "Power of cards and decks") marks overpowered cards.
- **Generate (K3):** the player gives theme, style, deck size and play style (e.g. "aggressive, many cheap fighters"). The small model writes names, concept and blocks (structured output like `characters/sheet_generator.py`); the engine checks rules and budget and fixes values deterministically. Idea helper like `CharacterGenerator.vue`.

### Card art (K3)

- One image per card definition, aspect 2:3 like the catalog preview images (`media/catalog_tile_image.py`). The style comes from the server's image style catalog, chosen per deck or set, with an override per card.
- The image is **illustration only**. Frame, name, values, rules text and rarity are drawn by the frontend in HTML/CSS on top, so texts stay translatable and readable and image models never have to render lettering.
- Generated as a background job for a whole deck (`/api/decks/{deck_id}/generate-images`) or for missing artwork on the current filter selection in "My cards" (`/api/cards/generate-images`), using the simple or advanced image model, with redraw and upload per card. Stored under `data/decks/<user_id>/` with UUID file names; every path goes through `backend.utils.path_security`.
- **Ember of both sides (implemented):** every event that changes Ember (`turn_start`, `play`, `ember`, `reroll`) logs what is left as `meta.ember`, so the portraits count along during the opponent's turn; costs float up beside the portrait and stand in the chronicle.
- **Dice of both sides (implemented):** the dice of each side lie right of its portrait, in the same size (`DuelDiceTray.vue`); rolls and rerolls tumble right there, in the tray, and nowhere else on the board (a reroll moves only its own die). Spent dice are dimmed and carry the icon of their use (attack, ability, Ember, sacrifice or dice price). The display follows the revealed log events (`utils/duelDice.ts`), because the opponent's whole turn is over when the server answers, and keeps the last roll until the next one. Abilities, like attacks and sacrifices, can only be used when the server lists them as legal (`utils/duelActions.ts`); a star then takes the value the ability needs. Every log event that spends a die carries its `die_index` (a sacrifice or a dice price its `die_indices`).
- **Deck cover (implemented):** every deck fills its 2:3 tile in "My decks" with its cover, which also appears on the deck choice of the lobby. The deck editor offers three sources: *Automatic* (the first card of the deck with artwork), *Card from the deck* (any illustrated card in it), or *Own image*. Own images are generated from a prompt (written or improved by the small model; empty = the deck's name, description and cards) in the deck's image style, or uploaded (PNG, JPEG or WEBP, at most 8 MB, cropped to 2:3 around the center). They are drafts until the deck is saved (`/api/decks/cover/{suggest-prompt,draft,upload}`, `deck_cover_api.py`, `engine/cards/deck_cover.py`); saving another choice deletes the previous own image. If the chosen card leaves the deck or has no artwork, the cover falls back to *Automatic*.
- Optional card back per deck and an image per die item.

### Export and import (K3)

- Format **`.deckz`**: a ZIP with `talewyrd.json` (deck, every own card it uses, format version) and `assets/` with the images. Base set cards are referenced by id, together with the owner's pictures of them. Cards travel as `.cardz` in the same layout; both formats, the import rules and the online library are described in [card_library.md](card_library.md).
- Import checks schema, deck rules, budget, image formats and file sizes; definitions whose id already exists get a new id.
- Adventures (K5) export their sets and NPC decks in the manifest and the images as `.adz` assets, like cut-scenes (`cutscenes/transfer.py`).

### In adventures (K4, K5)

- A **deck table** in the inventory shows the card binder and the session's decks. There the player builds decks only from cards owned in this adventure.
- Library decks are **off by default** in adventures; the author can allow them (`card_game.allow_library_decks`), like library heroes. Cards the adventure does not know can be excluded or capped.
- Each adventure turns the game on itself (`card_game.enabled`, default off). It works in every rule mode (rpg, story, chat).

## 4. First stage: duel in the portal (K1, K2)

A standalone duel in the portal, without an adventure or session. It uses the same rules core, AI and board as later matches in adventures.

### Flow

1. Open "Talewyrd" in the portal's sidebar. It is a page of the portal (`/?section=talewyrd`) with two tabs: **New duel** sets up a duel, **My duels** lists running duels (resume, delete), the record and finished duels. `/?duel=<deckId>` opens it with that deck preselected.
2. Pick **your deck** from "My decks" (at first starter decks from the base set and hand-built decks).
3. Pick the **opponent** from "My characters" (`UserCharacter`). The character's portrait, name and profile texts give the opponent a face and a personality for its lines. The player picks an own character the same way. Both sides are large portrait tiles; a click on the portrait or the deck opens a picture picker.
4. Pick the **opponent's deck**: one of your decks, a starter deck, "random fitting deck" or the character's saved favourite deck (preselected when there is one). Also pick skill (Novice, Adept, Master) and play style, and whether the opponent **plays in character** (off by default, remembered in the browser).
5. Pick the variant (quick or standard), the **format** (open or balanced), the **arena** (one of your own or a plain design), the dice for both players and the remark and speech options, then play. The duel fills the whole window; leaving it returns to the lobby. After the match: result, rematch (same characters, decks, arena, skill and play style), back.

### Arenas

An arena is the place of a duel. Players create, edit and delete their own (at most 50) under **My arenas** (`/arenas`, `ArenaLibraryView.vue`, opened from the lobby) or in the lobby's arena picker dialog (`DuelArenaPickerModal.vue`, opened from `DuelArenaPicker.vue`), where they choose one for the next duel; the choice is remembered in the browser (`useDuelPreferences.arenaId`). An arena holds:

- **Design:** one of the designs below.
- **Background image** (optional, 16:9): generated from a prompt that the small model suggests or improves (empty = the arena's name and design), in a chosen image style with the simple or advanced image model, or uploaded (PNG, JPEG or WEBP, at most 8 MB, cropped to 16:9 around the center). Images are drafts until the arena is saved, like card artwork. The background replaces the floor of the design; the red and blue halves are tinted lighter over it.
- **Music** (optional): a single track or a playlist of "My music" ([Player Music](player_music.md)); an audio file can be uploaded right there and lands in "My music". A single track loops, a playlist goes on in its order or shuffled. Mute, volume and the profile's *Music* switch apply. Music that was deleted leaves the arena silent.

**Default arenas** come with the server: one JSON file per arena in `backend/engine/cards/default_arenas/` with its background next to it, read by `engine/cards/arena_defaults.py`. A new file is a new default arena; a broken one is logged and left out. *My arenas* shows them, and "Copy to my arenas" gives the player an own copy with its own image (`GET /api/cards/arenas/defaults`, `POST /api/cards/arenas/defaults/{key}`).

```json
{ "name": "Boneyard", "style": "eldritch", "image": "boneyard.webp", "image_prompt": "Moonlit graveyard ...",
  "music": { "name": "Graves", "shuffle": true, "tracks": [
    { "title": "Dirge", "artist": "Jane", "url": "https://music.example.org/dirge.mp3" },
    { "title": "Fog", "file": "fog.mp3" }] } }
```

`style` is a design id (default `classic`); `image` (a `.webp`, `.png` or `.jpg` file name, 16:9), `image_prompt` and `music` are optional. `music` is a single track, or with a `name` a playlist (`arena_default_music.py`). A track has either a `url` or a `file` (an audio file in the same folder, copied like an upload and counted towards the player's upload space). Importing adds the music to "My music"; tracks and playlists the player already has are used again. Only ship audio you may distribute.

Data: `user_card_arenas` (`models/user_card_arena.py`, logic `engine/cards/arenas.py`), routes `/api/cards/arenas` (`cards_arenas_api.py`: list, create, update, delete, `image/{suggest-prompt,draft,upload}`; drafts are discarded with `/api/cards/art/discard`). `POST /api/duels` takes `arena_id`, stored in `card_duels.arena_id`; every duel answer carries the resolved `arena`, so a resumed duel and a rematch keep it and see later changes to it. Deleting an arena leaves its running duels in the plain design. Frontend: `lobby/DuelArenaPicker.vue`, `components/cards/arenas/`, `useDuelArenas.ts`, `useArenaMusic.ts` (playback over `useGameAudio`), `utils/arenaFloor.ts`.

### Arena designs

When a duel has no arena, the board falls back to a design from `SKINS` in `skins/skinRegistry.ts` (default Classic, `useDuelPreferences.arenaStyle`); board designs are chosen inside an arena rather than separately in the lobby. A design changes the floor, the cards, fonts and colors of the board, the bars, the hand and the chronicle. `skins/duelArena.css` describes each design with `--duel-*` tokens; `arena/arenaStyle.ts` reads the same tokens for the PixiJS board, so a new design needs its block there and nothing else. In every design the opponent's upper half is tinted red and the player's lower half blue. The card dialogs keep their neutral look.

### Technical notes

- Matches live in their own table `card_duels` (owner, state JSON with seed, result), endpoints under `/api/duels` with an owner check. A running match can be resumed.
- A `DuelRunner` in `backend/engine/cards/` runs a match independently of the `GameTurnManager`. In adventures the `CardMatchManager` later wraps the same runner and only adds session concerns (stakes, clock, triggers, checkpoints).
- The board is its own component (`CardDuelBoard.vue`), embedded by the portal's duel screen (`TalewyrdDuelScreen.vue`) and later by the in-game dialog. The lobby lives in `components/portal/cards/lobby/` (`TalewyrdLobby.vue`, state in `useDuelLobby.ts`). Hovering a fighter in the arena or a card in the own hand shows an enlarged preview with values, keyword explanations and rules text (`DuelCardHoverPreview.vue`), and for effects that count a discard pile what they are worth right now. Wherever rules text is shown, the dice it asks for are small pictures (`components/cards/CardRulesText.vue`, `CardDice.vue`, pieces from `utils/cardRulesSegments.ts`): the wanted face, a plus for "or more", a question mark for any face and a burning die for each sacrificed one. Screen readers, tooltips, the search and the stored `rules_text` keep the words. A button at the corner of each portrait shows the size of that side's discard pile and opens it (`DuelDiscardButton.vue`, `DuelDiscardModal.vue`); both piles are public (`discard` in the match view, the latest card last).
- Opponent lines as in section 6: small model with fallback lines, personality from the character sheet.
- Small statistics per opponent character (wins, losses) and per deck; they also help with balancing.
- **Experimental:** the lobby, "My cards" and "My decks" are marked "Experimental" with a short note: rules, cards and the deck format may still change, and saved decks and matches may be reset. A server setting hides the feature for all players while it is experimental.

## 5. Matches against NPCs (K4)

A match works like combat: it has its own state in the session, its own dialog over the stage, and takes over the input until it ends. The NPC plays by fixed rules; single LLM calls give it a voice.

- **Start:** NPC action "Challenge" (command `/card_challenge <npc>`, parsed like `/recruit`), a script (`tw.cards.challenge(npc, deck=..., stakes=...)`) or an NPC that challenges the player through a choice dialog. Pass 1 never starts matches.
- **State:** `entity_states["__card_match__"]` with seed, decks, hands, paths, dice, Ember, Vitality and log. Like `__combat__` it is part of every checkpoint; an interrupted match can be resumed.
- **Input:** while a match runs, `process_turn` routes actions to a `CardMatchManager` (like `TurnCombatManager._handle_combat_turn`): play card, assign die, reroll, end turn, concede. Free text goes to the NPC as a remark and gets a short reply.
- **UI:** `CardDuelModal.vue` next to `FightDialogModal.vue`: hand at the bottom, three paths per side, a dice bar with roll animation (rendering from `diceRolls.ts`), Ember and Vitality, a log on the right (like `CombatLogPanel`), the NPC portrait with a speech bubble.
- **End:** a result card in the chat (like `AdventureEndingCard`), stakes are transferred, one narration paragraph about the match, the clock advances by `card_game.minutes_per_match` (default 20).

### NPC settings (`metadata_json.card_player`)

- `deck_id` (a deck from the adventure's sets), `skill`, `style`, `taunts` (optional fixed lines).
- `stakes`: none, gold, an item or a favour by script. Only the NPC stakes cards: a winning player may get one of the NPC's cards; **an NPC never wins the player's cards**.
- `rematch`: any time, once per in-game day, or until the first win.
- `on_match_won_script` / `_text`, `on_match_lost_script` / `_text`; plus global `on_card_match_end` scripts with the NPC id as `target_id`.

### Links to the rest of the engine (K5)

- **Quests and awards:** guards like `tw.cards.wins_against("INNKEEPER") >= 1`, a new award condition "matches won". NPC memory can remember the match.
- **Scripts:** `tw.cards` (`challenge`, `give_card`, `give_pack`, `has_card`, `deck_size`, `wins_against`) records `ScriptChangeset.card_ops`, replayed by every changeset applier.
- **Play-Agent (K6):** plays matches with the same deterministic AI (like `agent_combat.py`).
- **Locks:** no match during combat or an open choice dialog; `POST /chat` only accepts match actions while a match runs.
- **Companions:** may comment as spectators later (banter), but do not play.

## 6. Opponent AI: rules plus single LLM calls

| Task | Who decides | When |
| --- | --- | --- |
| Play cards, assign dice, pick targets | Deterministic AI (`engine/cards/ai.py`): scores every legal move with a heuristic (damage, path control, card value, what a block would save) | Every opponent turn |
| Skill | Novice (random good moves), Adept (best heuristic), Master (looks two moves ahead) | Fixed per opponent |
| Play style | Cautious, aggressive, playful; shifts the heuristic weights | Fixed per opponent |
| Play in character (optional, lobby switch) | Small model: one call reads the character sheet into a temperament, one call per turn chooses among up to five turns the AI worked out; see below | Before the duel and on every opponent turn with a choice |
| Opening line, reaction to strong moves, win and loss lines | Small model, one line in character from the full character bio (`role`, `teaser`, `character`, `description`, `backstory`, `goal`, `tags`) with canonical lowercase `[audio tags]` for TTS; fallback lines include tags too | Start, key moments (at most every 2 turns), end |
| Reply to the player's remarks | Small model, one line in character (matching the player's language when replying); optional Auto-TTS enabled at duel start speaks opponent remarks aloud via `audioService` using the character's assigned voice | When the player writes during the match |
| Remarks of the fighter cards (optional, lobby switch) | Small model, one call for all fighters of both decks (name, flavor, abilities, image prompt): a line each for being played, attacking and falling (`engine/cards/fighter_remarks.py`). If it fails or takes longer than 45 seconds, the duel starts without them and says so | Written before the duel; a fighter speaks in about 35 % of its moments (`REMARK_CHANCE`), with at most one battle cry or last words per turn and every line once per duel |
| Narration after the match (adventures only) | Small or large model, one paragraph from the log and result | Once at the end |

Fighter remarks appear as a bubble at the card and as a `fighter_remark` event in the chronicle, each with a voice cast from the card texts. With Auto-TTS on, a second switch decides whether they are spoken too. Unsaid lines stay on the server, because they would give away the opponent's deck.

### Playing in character

With `in_character` in `POST /api/duels` the opponent plays like the character it is (`engine/cards/character_play.py`):

1. **Temperament** (`temperament.py`): before the duel, the small model rates the character sheet on four traits from -2 to 2 (boldness, loyalty to its fighters, patience, vengefulness) and sums up how it plays in one sentence. The traits shift the heuristic weights of the chosen play style by a few percent per step. The temperament is stored in the match state (no table column) and never reaches the client. If it cannot be read (no model, an error or 30 seconds without an answer), the duel starts with the plain AI and says so (`in_character_failed`).
2. **Turn plans** (`turn_plans.py`): on its turn the AI plays the whole turn with its own weights and with four other aims (strike, protect, hunt fighters, hold back). Equal turns count once, and a turn that is much worse than the AI's own is left out; Novice may stray the furthest, Master hardly.
3. **Choice:** the small model gets the sheet, both boards, the recent public events with the player's remarks, and the plans. It returns the number of a plan and a line, spoken before the first move and at most every second round. When only one plan is left, no call is made. After an error, an unknown number or 12 seconds the AI's own turn is played.

Every plan is a turn the rules allow, so the model can make neither an illegal nor a hopeless move. With this option a duel no longer follows from its seed alone. The simulator and the balancing never use it. The answers to `POST /api/duels` and `/action` carry `in_character`; the board then shows that the opponent is thinking.

The LLM never sees the player's hand. Reactions only get the public events (card played, damage, score).

## 7. Code hooks

New code goes into its own package `backend/engine/cards/` (rules, state, effects, AI, generation, `DuelRunner`) and, for K4, `backend/engine/turn/cards/` for the match manager.

| Part | Model in the code | What carries over |
| --- | --- | --- |
| Match manager | `engine/turn/combat/manager.py` (`TurnCombatManager`), `context.py` (`__combat__`) | State in `entity_states`, input routing, end with loot |
| Opponent lines | `engine/turn/combat/banter.py` | One-line prompt, mood by score, fallback lines |
| Match dialog | `components/game/FightDialogModal.vue`, `components/game/combat/` | Modal layout, log panel, card hand (`CombatAbilityHand.vue`) |
| Dice | `engine/rules/dice_command.py` (`secrets`), `diceRolls.ts` | Randomness, die rendering |
| Challenge | `/recruit` in `interaction/command_parser.py`, `party/companion_recruit.py` | NPC action, command, success and failure hooks |
| NPC metadata | `companion` block (`party/companion_config.py`) | `card_player` block with normalization |
| Item types | `item_type` on `WorldEntity`, `rules/item_payload.py`, `scripting/item_ops.py` | `CARD`, `CARD_PACK`, `DIE` |
| Script API | `tw.party` (`scripting/party_proxy.py`, `party_ops`) | `tw.cards` with `card_ops` |
| Library | `UserCharacter`, `/api/characters`, `CharacterLibraryView.vue`, `.twe` | `UserCard` / `UserCardDeck`, `/api/cards` / `/api/decks`, `CardCollectionView.vue` / `DeckLibraryView.vue`, `.cardz` / `.deckz` |
| Generation | `characters/sheet_generator.py`, `CharacterGenerator.vue` | Structured output, idea helper, small model |
| Card art | `media/catalog_tile_image.py` (2:3), image style catalog | Aspect, style instruction, model choice |
| Adventure data | `AdventureTemplate.cutscenes`, `cutscenes/transfer.py` | `card_sets`, `card_game`, `.adz` assets |
| Agent | `engine/agent/agent_combat.py` | Deterministic player |

Project rules that apply (`.claude/rules/`): paths only through `backend.utils.path_security`; endpoints check the owner (duels, decks) and session endpoints resolve the session with `user_id` and join `tests/test_session_ownership.py`; `backend/engine` never imports `backend.api`; the `tw.cards` API is documented in `docs/scripting_engine.md` and `frontend/src/utils/twScriptApiDefinitions.ts`.

## 8. Stages

Effort S/M/L. K1 to K3 stay outside adventures and are experimental; K4 to K6 bring the game into adventures, only once the portal duel works well.

1. **K1 Rules core (L):** `engine/cards/` with state, turn sequence, effect blocks, deck check, balancing budget, `DuelRunner` and a deterministic AI with three skill levels; a base set (200 cards by now) and five starter decks in both variants. Tests and a simulator (AI vs AI, win rates per deck); no UI yet.
2. **K2 Portal duel (L):** "My cards" with grid, filters and details, "My decks" in a simple form (build by hand from the base set, check, save), `card_duels` and `/api/duels`, the duel page with deck and opponent choice from "My characters", `CardDuelBoard.vue`, opponent lines, statistics, experimental badge and server switch.
3. **K3 Generate and design decks (L):** own cards in "My cards" (duplicate, edit, generate single cards, `.cardz` import and export), deck generation with the small model, card art in a chosen style as a background job, `.deckz` export and import.
4. **K4 Matches in adventures (L):** item types `CARD` / `CARD_PACK` / `DIE`, card binder, `card_player` block, `/card_challenge`, `CardMatchManager` around the `DuelRunner`, in-game dialog with the same board, result card, stakes, checkpoints.
5. **K5 Author tools (M):** editor page "Card game" (sets, cards, NPC decks, adventure switch), `tw.cards`, triggers, quest and award conditions, manifest and `.adz`, validator, library decks in adventures.
6. **K6 Extensions (M):** World-Builder and blueprint (`[CardSet]`, `[Deck]`), Play-Agent as card player, per-card scripts, counter cards, tournaments, companion spectator banter.

### Planned: rules expansion (ideas, not built)

Suggested order. Each step is simulated against all starter decks before the next one starts.

1. **Enchantments (L).** Three slots per side beside the paths, lasting or permanent. Dice are laid on them and their faces and number decide the effect (three sixes destroy an enemy fighter, two fives deal 3 damage to all enemy fighters). The slots with the existing seals are built (stage S1), and cards break seals or destroy fighters (stage S2); charging seals with dice follows. Comes with cards that destroy enchantments. Concept with rules, board, engine and stages: [talewyrd_enchantments.md](talewyrd_enchantments.md).

Later, after K6: player-vs-player matches with library decks.

## 9. Decisions (Dec 2026)

- Opponent deck in the portal: chosen per duel; a character can store a favourite deck that is preselected.
- In the portal the player picks both their own character and their opponent from "My characters", and the PixiJS arena renders generous frameless corner portraits, both on the left (opponent above, player below). Each portrait tile carries its side's status (name, Vitality, Ember, hand, deck) at the lower edge. The three seal slots form a column right of the side's paths, at the right end of the strip on narrow boards (`DuelSealSlots.vue`: picture and turns left, rebuilt from the revealed log by `utils/duelSeals.ts`; pointing shows the card, a click its details), so the fighter cards use the full height beside them; `arena/boardLayout.ts` computes the sizes and, on narrow boards, moves portrait and status into strips above and below the cards. Below the board, a slim line says what to do next and, for a chosen die, offers Ember and the reroll. An own fighter with an ability that can be used now shines violet and wears a spark (gold stays for attacks and targets). A click opens its abilities (`DuelAbilityPanel.vue`, `composables/useAbilityPanel.ts`): usable ones as buttons, the others greyed out, those that work on their own with the keywords below, and the block. The chosen ability then asks for its dice, of which only the fitting ones glow, and for its target. With a die chosen first, a click on a fighter that can take it attacks. While a move needs more than one choice, the line leads through it (`composables/useDuelMove.ts`, `utils/duelMoves.ts`): pay dice, click a glowing path, click the seal to replace or to break, click a glowing fighter; a card or ability with a dice price and nothing to aim at asks for *Pay and play*, *Sacrifice* or *Use ability*; under it lie the hand and the large End Turn button with Concede. Clicking an own fighter that does not shine, while no card or die is chosen, makes it block, a second click takes that back; a blocking fighter wears a shield. A fighter holding an attack die shows the damage its attack will deal, Might plus die, in the green of a bonus (the gold corner badge keeps the die's `+N`, the hover preview says `Might 1 (die +1)`), so even a 0-Might fighter reads as the 1 it will hit for. End Turn shines when no card, attack, ability or sacrifice is left. A trick of the opponent appears large in the middle of the board for 4.5 seconds (3 at fast speed) before its effect plays; a click or Esc goes on at once (`DuelTrickReveal.vue`, `composables/useTrickReveal.ts`). The chronicle on the right collapses to a narrow rail (remembered in the browser).
- Cards collected in an adventure stay in the session.
- Library decks are off in adventures unless the author allows them.
- Stakes are gold, items or favours; NPCs never win the player's cards.
- Effects are fixed building blocks first; per-card scripts in K6 at the earliest.
- No counter cards at the start; K6 at the earliest.
- Six-sided dice only (standard, weighted, star joker). The first version also had d4, d8, d10 and d12; they were removed because the cards only ask for faces 1 to 6. Duels saved with such dice stay playable.
- Player-vs-player matches are a later stage after K6.
- Name: Talewyrd.
- K1 to K3 are a side project outside the roadmap and marked experimental.
- A separate card manager "My cards" (filters, duplicate, single-card generation, import/export) feeds one or more decks.
