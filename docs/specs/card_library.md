# Card Library: Discovering and Sharing Cards and Decks

Status: **stages L1 (packages: export and import of files), L2 (repositories, admin sources,
build script) and L3 (browser) implemented**; L4 and L5 are a concept. Extends [Talewyrd](talewyrd_card_game.md) stage K3 and
replaces the `.twc` / `.twd` formats planned there.

Players can browse cards and decks from online repositories and install them into *My cards* and
*My decks*, the same way *Browse Library* works for adventures. Admins choose the repositories.
One package format serves the browser, manual import and export:

| Suffix | Content |
| --- | --- |
| `.cardz` | One or more cards. A single card is a package with one entry; a selection or a whole set uses the same file type. |
| `.deckz` | One deck with every card it needs that is not in the base set, and its owner's pictures of the core cards in it. |

The model is the [adventure library](adventure_library_format.md). This document only describes what
is different for cards.

## 1. Package format

Both files are plain ZIP archives like `.adz`, with the same layout:

```text
talewyrd.json          manifest (required)
assets/<name>.<ext>    card art, optional cover (png, jpg, webp)
```

A shared manifest name and envelope mean one reader, one writer and one set of limits. `kind`
decides what the package holds, and it must match the file suffix.

### `.cardz`

```json
{
  "format": "TalewyrdPackage",
  "version": "1.3.0",
  "kind": "cards",
  "package": {
    "origin_id": "6f0c2b1e-0d0f-4a57-9c39-0f5a3c1d7e21",
    "title": "Harbor Town",
    "description": "Smugglers, lanterns and salt fog.",
    "release": "1.1.0",
    "author": "Jane Doe",
    "copyright": "© 2026 Jane Doe",
    "license": "CC BY 4.0",
    "license_url": "https://creativecommons.org/licenses/by/4.0/",
    "language": "en",
    "age_rating": 12,
    "content_warnings": [],
    "cover": "assets/cover.webp"
  },
  "cards": [
    {
      "origin_id": "b1a6b0f4-5a86-4b43-8a0b-6f1d0f4f2c11",
      "image": "assets/harbor_lantern.webp",
      "definition": { "id": "HARBOR_LANTERN", "name": "Harbor Lantern", "kind": "FIGHTER", "cost": 2 }
    }
  ]
}
```

`definition` is a complete `CardDefinition` without `image_url` and `origin`. Each card keeps its
own author, copyright and license; the package fields describe the collection.

A copy of another work names it in `based_on` (format 1.2.0), in the card's `definition` or, for a
deck, in `package`: `{"name": "Harbor Lantern", "author": "Jane", "version": "1.2", "origin_id": "b1a6..."}`.
Copies of core cards have the origin `CORE:<card id>`. The field is a note by the exporting server, not
a proof: files are not signed.

### `.deckz`

The same envelope with `"kind": "deck"`, the same `cards` list, and a `deck` block:

```json
{
  "deck": {
    "variant": "quick",
    "image_style": "Dark Fantasy",
    "cards": [
      { "card_id": "EMBER_FOX", "count": 2, "base": true, "image": "assets/ember_fox.webp" },
      { "card_id": "HARBOR_LANTERN", "count": 2 }
    ]
  }
}
```

- `base: true` refers to a base set card, which is never packed: every server has it. Its optional
  `image` (format 1.3.0) is the author's picture of it, because servers have no artwork for core cards.
- The deck's cover choice travels with it: an own cover image as `package.cover`, a chosen card as
  `deck.cover_card_id`. Without either, the cover is automatic. `package.cover` is always filled on
  export when the deck has artwork, so the browser can show it; `deck.cover_source` (`auto`, `card`,
  `image`) says whether an import stores that file as the deck's own image.
- Dice are not part of a deck, they are chosen per duel. The `dice_bag` of packages in format 1.0 is
  ignored.
- Every other `card_id` must appear in `cards`. A package with a missing card is rejected.

### Versions

- `version` is the format version. A newer major version than the server knows is rejected; unknown
  fields of a newer minor version are reported as a warning.
- `release` is the author's version of the content and drives update detection.

### Writing packages without the app

`scripts/card_workshop.py` builds packages from one hand-written JSON source with own cards and any
number of decks (`engine/cards/packages/source.py`). It lists the base cards (`catalog`), finds
abilities that can never have an effect and unusual budgets (`check`, `engine/cards/card_lint.py`),
plays the decks against the starter decks (`simulate`), writes `.deckz` / `.cardz` (`pack`) and imports
them on a server (`install`). Source format and design advice are in the agent skill
[taleweaver-card-creator](../../.claude/skills/taleweaver-card-creator/SKILL.md).

### Booster packs (planned, L5)

A `.cardz` may later carry an optional block that turns its cards into a booster pool:

```json
{ "booster": { "cards_per_pack": 5, "guarantees": [{ "rarity": "RARE", "count": 1 }] } }
```

Without the block, or on a server that does not know it, the package is a plain set of cards. L1
ignores it. How packs are earned and opened is decided in that stage.

### Identity

A card's `id` (`HARBOR_LANTERN`) is only unique within one player's collection, so it cannot
identify a card across servers. Cards and decks therefore get an `origin_id` (UUID), as adventures
have. It is created on the first export and kept on re-export. Duplicating a card or deck gives the copy
no `origin_id`, so it becomes a new work.

### Originals and copies

An installed card or deck is an **original**: its content has the hash stored at install time
(`source_hash`; `engine/cards/packages/provenance.py`). Core cards are originals too.

- **Read-only.** Originals cannot be edited, only copied, updated by a newer release or deleted. A copy
  is an own work with its own identity. It keeps the artwork and names its source in `based_on`; players
  cannot remove that note, and copies of a copy pass it on.
- **Passed on unchanged.** Exporting an original writes the author's identity, version and credits, whatever
  the export dialog says.
- **Changed before the lock existed.** Such cards and decks show as *Modified* and stay editable. Their next
  edit or export turns them into an own work that is based on the original.
- **Deck limit.** Cards with the same rules as another card in the deck share its limit of 2 copies, so a
  copy does not allow four of the same card.

### Artwork

| Card | Its picture |
| --- | --- |
| Own or generated, not exported yet | Free to add or change at any time. |
| Own, already exported | Free to change; the next export needs a new version. |
| Original without artwork (core cards too) | The player may add a **personal picture**. It does not count as a change and is not exported with the card. Pictures of core cards travel with an own deck, see below. |
| Original with artwork | Only in a copy. |

An update of an original that still has no artwork keeps the personal picture. An exported deck shows no
personal picture on its cover either, with one exception: the picture of a core card that the player picked
as the cover of their own deck.

**Pictures of core cards** go along when an own deck is exported (`packages/core_pictures.py`), so the
deck looks the same elsewhere. They count towards the released version of the deck. On import, core
cards without a picture take the one from the file; a picture the player made is never replaced. The
row of the core card remembers the deck a picture came with (`art_source`): a newer release of that deck
may replace it, passing the installed deck on includes it, and own decks leave it out.

### Released versions

An export stores the version and the content hash of every own card and deck (`released_version`,
`released_hash`). The same content can be exported again under the same version. Once it was changed,
artwork included, it needs a higher version: the export answers 409 with
`{"message", "changed_since_release": [names]}`, the dialog asks, and `raise_versions: true` raises the last
number of each version (`packages/releases.py`: `1.0` -> `1.1`, `beta` -> `beta.1`).

## 2. Import

Manual import and library install run the same code: `engine/cards/packages/` reads, checks and
returns a plan, and only the confirmed plan is written.

1. **Read:** size limits, safe paths, manifest schema, suffix and `kind` agree.
2. **Check:** cards are validated like cards from the designer. `rules_text` is always generated
   again, never taken from the file. Decks run through `validate_deck`.
3. **Plan:** for each card, compare `origin_id` with the player's collection:

| Situation | Result |
| --- | --- |
| Unknown `origin_id`, free `id` | Added. |
| Unknown `origin_id`, `id` already used | Added with a new `id` (`HARBOR_LANTERN_2`); the deck's references follow. |
| Known `origin_id`, same content | Skipped, the existing card is reused. |
| Known `origin_id`, other content, not edited locally | Updated; an older release is offered, but not preselected. |
| Known `origin_id`, edited locally (own exported works, or changed before originals became read-only) | The player chooses: keep mine (default), or add the new one as a copy. |

4. **Preview:** the player sees cards, the deck's core cards (`core_cards`) and which of them take their picture from the file, warnings (overpowered cards, invalid deck, changed ids) and the
   license before confirming.
5. **Write:** one database transaction. Images are stored as new files below `data/decks/<user_id>/`.

"Edited locally" compares a content hash stored at install time with the current definition; a personal
picture does not count. "Add as a copy" names the package as the copy's source.

An overpowered card or an invalid deck is a warning, as it is for the player's own cards. An invalid
deck stays invalid for duels until the player fixes it.

### Export

- *My cards*: one card from its detail view, or a selection of the own cards the filters show, as one
  `.cardz`.
- *My decks*: one saved deck as `.deckz`, from the deck editor.
- Base set cards cannot be exported on their own; an own deck takes your pictures of them along.
- The dialog asks for an age rating, because libraries hide unrated packages by default.
- The export dialog pre-fills credits from the player's profile (`content_credits`) and warns when a
  contained card has a license such as "All rights reserved" and another author.

## 3. Repositories

A source is an HTTPS base URL, as for adventures. Its index is a separate file, so one repository can
serve adventures and cards side by side:

```text
<base>/card-library.json
<base>/decks/<slug>/talewyrd.json
<base>/decks/<slug>/assets/...
<base>/cards/<slug>/talewyrd.json
<base>/cards/<slug>/assets/...
```

Packages are stored unpacked. Covers and card art can then load directly in the browser, and Git
diffs stay readable. The server fetches the listed files, builds the `.cardz` or `.deckz` in memory
and imports it.

```json
{
  "schema": 1,
  "name": "Community cards",
  "description": "Cards and decks by the TaleWeaver community.",
  "packages": [
    {
      "id": "6f0c2b1e-0d0f-4a57-9c39-0f5a3c1d7e21",
      "kind": "deck",
      "slug": "harbor-smugglers",
      "title": "Harbor Smugglers",
      "teaser": "Fast fighters that strike from the fog.",
      "version": "1.1.0",
      "author": "Jane Doe",
      "language": "en",
      "license": "CC BY 4.0",
      "cover": "assets/cover.webp",
      "format_version": "1.1.0",
      "age_rating": 12,
      "content_warnings": [],
      "size_bytes": 2400000,
      "variant": "quick",
      "cards": [
        { "name": "Ember Fox", "kind": "FIGHTER", "cost": 1, "rarity": "COMMON", "count": 2, "base": true },
        { "name": "Harbor Lantern", "kind": "FIGHTER", "cost": 2, "rarity": "UNCOMMON", "count": 2, "image": "assets/harbor_lantern.webp", "origin_id": "0b7c..." }
      ],
      "files": ["talewyrd.json", "assets/cover.webp", "assets/harbor_lantern.webp"]
    }
  ]
}
```

`cards` is a short summary, so the browser can search and filter without extra requests. The
`origin_id` of a packed card tells it which cards a player already has; base cards have none, but may have an `image`.
The index is capped at 2 MiB, like `library.json`. A broken entry is skipped, the others stay usable.

Only `id`, `kind`, `slug`, `title`, `version` and `files` are required. `id` is the package's
`origin_id`; a download whose manifest names another one is refused.

### Building a repository

`scripts/build_card_library.py` checks every package with the importer's own reader, so a repository
that passes can be imported:

```bash
# Unpack exported files into decks/<slug>/ and cards/<slug>/ and rebuild the index
poetry run python scripts/build_card_library.py unpack /path/to/my-cards \
  ~/Downloads/*.deckz ~/Downloads/*.cardz --name "Community cards"

# A newer version of a known package goes back into its folder
poetry run python scripts/build_card_library.py unpack /path/to/my-cards \
  ~/Downloads/harbor-smugglers.deckz --overwrite

# After manual edits, and before publishing
poetry run python scripts/build_card_library.py build /path/to/my-cards
poetry run python scripts/build_card_library.py check /path/to/my-cards --strict
```

It warns about packages or cards without a license and packages without an age rating (`0`, `6`,
`12`, `16`, `18`). Hosting works as described in
[Hosting a custom adventure library](../custom-adventure-library.md#5-hosting-options).

## 4. Admin settings

*Admin → Catalogs → Card sources*, next to *Adventure sources* and built from the same component:

- add, rename, reorder and remove up to 20 sources; GitHub page addresses are accepted,
- show or hide the built-in source and pick the default source,
- a **Test** button that loads the index, also before saving, and reports the number of decks and card
  packs, broken entries and packages the age rating policy hides.

The age rating policy is **shared** with adventures. It is a rule of the server, and two settings for
it would sooner or later differ. The built-in source comes from
`CARD_LIBRARY_URL` (default: the `main` branch of
[`jschm42/taleweaver-cards`](https://github.com/jschm42/taleweaver-cards)).

The settings live in a new column `ServerSettings.card_library_settings` (migration). The section and
all endpoints are only available while Talewyrd is switched on.

## 5. Browser

*Browse library* opens from *My cards* and *My decks*, on the matching tab. The last source is
remembered per browser:

```text
+--------------------------------------------------------------+
| Card library            Source [Community cards v] [Refresh] |
| [ Decks 12 ] [ Card packs 30 ]        Search [____________]  |
| Kind v   Rarity v   Variant v   Language v   [ ] Installed   |
+--------------------------------------------------------------+
| +----------------+   +----------------+                      |
| |         Update |   |            12+ |                      |
| |  cover image   |   |  cover image   |                      |
| | Ember Court    |   | Harbor Smugg.. |                      |
| | Standard, 30   |   | Quick, 15      |                      |
| |[Details][Updat]|   |[Details][Inst.]|                      |
| +----------------+   +----------------+                      |
+--------------------------------------------------------------+
```

- Packages and the decks in *My decks* are 2:3 tiles (`DeckTile.vue`): the cover fills the tile, and a
  dark fade carries title, details and buttons, like on a card. A top and a side face, the edge of the lid and
  a thumb notch hint at a deck box.
- The search covers titles, teasers, authors and card names. *Kind* and *Rarity* find packages with at
  least one card that matches both.
- **Details** show every card, credits, license and size, and for decks the cost curve and kind
  distribution. The server downloads only the package's manifest for this; the browser loads the
  artwork from the source.
- **Install** shows the import plan only when there is something to decide or warn about. Otherwise
  it installs right away. Both ways end with *Open deck* and, for a legal deck, *Play a duel*, which
  opens the duel lobby with that deck selected (`/?duel=<deck id>`).
- The cards of a package appear in *My cards* with origin *Library*.
- A card pack counts as installed once all of its cards are in the collection; before that, the
  browser says how many are. Its version is the oldest release among them.
- An update is offered when the listed version is higher than the installed one. Cards that did not
  change take over the new release, so the offer ends after one update.
- Packages above the server's age rating are only counted, not listed, and cannot be installed.
- *My decks* and *My cards* mark installed decks and cards that have a newer release in any source.
  *View update* opens that package in the browser; updates never install themselves. The cards of a
  deck are updated with the deck, so only the deck is marked. Cards get a
  mark of their own when they belong to a completely installed card pack.
  A deck or card the player changed is never overwritten, and the notice says so.
- Deleting a deck offers to delete the installed cards that no other deck uses. The option is off by
  default, names the cards, and never lists own cards, copies or cards the player changed.

## 6. Technical outline

Most of the adventure library does not depend on adventures: sources, URL rules, cache, commit
pinning, limited downloads and image CSP. That part moves into `backend/services/library_core/`, and
both libraries use it. Copying it would mean fixing every security problem twice.

| Part | Place |
| --- | --- |
| Shared sources, fetching, caching, CSP origins | `backend/services/library_core/` (extracted from `adventure_library/`) |
| Card index, package download, updates | `backend/services/card_library/` |
| Package reader, writer, import plan | `backend/engine/cards/packages/` |
| API | `cards_library_api.py`, `cards_transfer_api.py` in `backend/api/routes/` |
| UI | `components/cards/library/`, state in `useCardLibrary.ts`; `useLibrarySources.ts` serves both libraries |

New columns: `origin_id`, `source_release` and `source_hash` on `user_cards` and `user_card_decks`.
Both also have `released_version` and `released_hash` for own exported works.
Decks also get `credits` (author, copyright, license, `based_on`), so a re-export keeps them. Cards imported from
a file have the origin `imported`, cards installed from a source `library`.

| Endpoint | Purpose |
| --- | --- |
| `POST /api/cards/export` | `{card_ids, package}` as `.cardz`; `package` holds title, description, release and credits. |
| `POST /api/decks/{id}/export` | `{package}`: one deck as `.deckz`. Both exports take `raise_versions` and answer 409 for works changed since their release. |
| `POST /api/cards/{id}/duplicate`, `POST /api/decks/{id}/duplicate` | An own copy that names its source. |
| `PUT /api/cards/{id}/artwork` | `{image_prompt, image_style, art_draft_url}`: the personal picture of an original without artwork; 403 when it has one, 409 for own cards. |
| `POST /api/cards/import/preview` | Upload; returns the plan and a short-lived import id. Writes nothing to the collection. |
| `POST /api/cards/import/{import_id}` | Carries out the plan with the player's decisions. |
| `GET /api/cards/library/sources` | Available sources and the default. |
| `GET /api/cards/library/catalog?source=` | Packages with install state. |
| `POST /api/cards/library/refresh?source=` | The same without the cache. |
| `GET /api/cards/library/package?source=&id=` | Every card of one package, with the deck's validation. |
| `GET /api/cards/library/updates` | Installed decks and cards with a newer release; a source that does not answer is left out. |
| `GET /api/decks/{id}/unused-cards` | Installed cards only this deck uses; `DELETE /api/decks/{id}?remove_cards=true` deletes them too. |
| `POST /api/cards/library/install` | `{source, id}`; answers `{result, plan}`: the finished install, or the import plan to confirm with `POST /api/cards/import/{import_id}`. |
| `GET` / `PUT /api/settings/card-library` | Admin settings. |
| `POST /api/settings/card-library/test` | `{url}`: loads an index and describes it (admins only). |

`library`, `import` and `export` are fixed path segments and must be registered before
`/api/cards/{card_id}`.

### Security

- Clients name a source id and a package id, never a URL (CWE-918).
- Listed paths are checked before they become a URL or a file name; stored files get UUID names
  (CWE-22).
- Limits: 50 MB per package, 10 MB per image, 200 cards, 250 ZIP entries, and
  200 MB unpacked, counted while reading.
- Images are opened and checked with Pillow. SVG is not allowed.
- Cards contain only the fixed effect blocks. Packages never carry scripts; if K6 adds scripts per
  card, they need their own decision here.
- License links must start with `http://` or `https://`.
- Every import belongs to the signed-in user, and import ids are bound to that user. A checked upload
  waits for its confirmation for one hour, at most three per user.

## 7. Stages

| Stage | Content | Effort |
| --- | --- | --- |
| **L1 Packages** (done) | `.cardz` / `.deckz` export and import with preview, `origin_id`, migration | M |
| **L2 Repositories** (done) | `library_core` extraction, card index, admin section, `build_card_library.py` | M |
| **L3 Browser** (done) | Dialog with decks and card packs, details, install | M |
| **L4 Updates** (done) | Update marks, local changes, removing unused cards, public repository with a first test deck | S |
| **L5 Booster packs** | Optional `booster` block, opening packs | M |

L1 is useful alone: players can already swap files. L2 starts with a pure refactoring that the
existing adventure library tests must pass unchanged.

## 8. Decisions

The first and the license question are decided; the others are proposals.

| Question | Answer |
| --- | --- |
| May a `.cardz` hold several cards? | Yes (decided). Otherwise a set of 40 cards is 40 files, or needs a third format. |
| Separate source list for cards? | Yes, as requested. A repository with both content types is entered in both lists. |
| Who may install? | Every player, into their own collection. Nothing is shared on the server. |
| Which license covers the built-in repository? | CC BY 4.0 for its cards and art (decided). |
| May players publish from the app? | Not in this concept. Publishing stays a pull request to a repository, where somebody reviews content and licenses. |
