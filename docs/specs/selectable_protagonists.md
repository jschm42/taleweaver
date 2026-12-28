# Selectable Protagonists & Character Library

Status: implemented (phases 1-5: presets and selection, character library, library heroes in adventures, generation, characters).

An adventure has one or more **characters**; the player **picks one when a session starts**,
or plays a character from their own **character library**. Only one hero plays per session;
companions stay a separate feature. Every character of an adventure is a full sheet with its
own stats, starting items, combat skills and triggers; there is no separate default
protagonist any more. An adventure without any character is invalid: it cannot be started,
and the player is offered to play as the **Ghost**, a plain stand-in.

The library and its **character editor** live outside the adventure editor, so players build
characters once and bring them into any adventure that allows it.

---

## 1. Concepts

| Term | Meaning |
| --- | --- |
| **Character sheet** | Who a hero is: profile, portrait, voice, vitals, attributes, talents, tags. The shape of library characters and `.twe` (`engine/characters/sheet.py`). |
| **Character** | One playable hero of an adventure: a character sheet plus its starting items, EXP and triggers (`engine/characters/character.py`), stored in `character_presets`. |
| **Library character** | A character sheet owned by a user (`UserCharacter`), usable in every adventure that offers own characters (`hero_sources` `library` or `both`). It brings no items; the adventure's **library kit** equips it. |
| **Ghost** | The stand-in protagonist (id `GHOST`, `roster.ghost_sheet`): attributes 10, 100 HP and stamina, 0 mana, no items, no portrait. Offered only while the adventure has no character. |
| **Session hero** | The `Avatar` row of a session, built from the chosen character (or library sheet plus library kit) at session start. |

Item ids only exist inside one adventure, so library characters never carry items.

---

## 2. Character sheet

Normalized by `engine/characters/sheet.normalize_sheet`; an adventure character adds the fields
of `character.normalize_character`.

```json
{
  "id": "ROGUE",
  "name": "Mira Vex",
  "role": "Rogue",
  "teaser": "A thief who owes the wrong people.",
  "description": "Grew up in the harbor district ...",
  "goal": "Pay off her debt before the winter fair.",
  "character": "Sardonic, loyal to a fault, hates the dark.",
  "appearance": "slim woman, short black hair, leather coat, scar on chin",
  "profile_image": "assets/hero_rogue.png",
  "voice": "custom:abc123",
  "tags": ["human", "thief", "female"],
  "hp": 90, "stamina": 80, "mana": 20,
  "strength": 9, "dexterity": 16, "intelligence": 12,
  "wisdom": 10, "charisma": 14, "armor_class": 12,
  "talents": [{"id": "LOCKPICK", "name": "Lockpicking", "...": "..."}],
  "special_actions": [],
  "exp": 0,
  "starting_inventory": ["LANTERN", "LOCKPICKS"],
  "starting_equipment": {"MainHand": "DAGGER", "Chest": "LEATHER_COAT"},
  "on_hp_change_script": "", "on_hp_change_text": "",
  "on_status_change_script": "", "on_status_change_text": ""
}
```

| Field | Rules |
| --- | --- |
| `id` | Characters: upper case `A-Z 0-9 _`, max 40, unique in the adventure; `GHOST` is reserved. Library: UUID (not shown to authors). |
| `name` | Required, max 100. |
| `teaser` | One line for the selection card, max 160. |
| `description`, `goal`, `character` | Max 1000 each. |
| `appearance` | English image keywords, max 300. |
| `profile_image` | `assets/...` in `.adz` / `.twe`, `/data/...` in the database. |
| `voice` | Voice-list id or `custom:<ElevenLabs id>`. |
| `tags` | 0-12 tags, each `^[a-z0-9_-]{1,32}$`, stored lower case and unique. Scripts branch on them (section 7). |
| vitals | `hp`, `stamina`, `mana` (start = max). |
| attributes | `strength`, `dexterity`, `intelligence`, `wisdom`, `charisma`, `armor_class` (1-99). |
| `talents`, `special_actions` | As on NPCs and the old protagonist (`engine/rules/talents.py`, `engine/combat/special_attacks.py`). |
| `exp` | Starting experience (characters only). |
| `starting_inventory`, `starting_equipment` | Item ids of the adventure's objects, at most 40; equipment slots `Head`, `Neck`, `Chest`, `Back`, `Arms`, `Hands`, `Waist`, `Legs`, `Feet`, `Ring_1`, `Ring_2`, `MainHand`, `OffHand` (aliases such as `Ring`, `Finger`, `Wrist`, `Belt`, `Cloak` are mapped by `engine/rules/equipment_slots.py`) (characters only). |
| triggers | `on_hp_change_script/_text`, `on_status_change_script/_text`, run while this character is played (characters only). |

---

## 3. Adventure data

### 3.1 Storage (the roster)

All characters live in `AdventureTemplate.character_presets` (max 8), the settings in
`character_selection`; `character_selection.roster_version = 2` marks this model. The only way to
read them is `engine/characters/roster.py`:

- `load_roster(db, adventure)` returns `(characters, selection)`. An unmarked adventure (an old
  database row or file) is read as a **legacy** adventure: its template protagonist (the oldest
  template `Avatar` row, else the manifest's `protagonist` block, else a plain default) becomes
  character `HERO` and goes through `legacy_roster.upgrade_legacy_roster`.
- `upgrade_legacy_roster` is the one conversion, shared by the migration, the importer and the
  manifest applier: the protagonist becomes `HERO` with the old `default_tags` / `default_teaser`;
  a preset without items gets a copy of the protagonist's kit; the old tag-based
  `starting_kit_extras` are folded into every character with the tag; the marker is set.
- `ensure_roster` stores a legacy adventure as a roster (the editor does this on its first write);
  `store_roster` normalizes, stores and mirrors the roster into `original_manifest` (its
  `protagonist` block is a copy of the preselected character, so older TaleWeaver versions can
  still read the file).
- Migration `c2e4a6b8d0f1` converts every stored adventure and deletes its template `Avatar` row
  unless a session still points at it. It is idempotent and resumes after an interruption.

The editor reaches a character through `character_view.CharacterAvatar`, an `Avatar`-shaped view
whose attribute assignments write straight into the roster.

`character_selection`:

| Field | Default | Meaning |
| --- | --- | --- |
| `hero_sources` | `adventure` | What players may play: `adventure` = the prepared characters only, `library` = only their own characters (from their library, or one they create at the start), `both` = the player first picks prepared heroes, own characters or a new one (section 5.1). Data with only `allow_library: true` reads as `both`. |
| `mode` | `fixed` | Applies to the prepared characters. `fixed`: the preselected character plays (next to own characters it is the only prepared card). `choose`: the player picks. With one prepared character the mode is always `fixed`. The editor switches the mode to `choose` when the author picks `both` with two or more characters; the author may set it back to `fixed`. |
| `default_hero_id` | first character | Character for `fixed` mode and the preselected card. |
| `known_tags` | `[]` | Tags the adventure reacts to. The editor suggests them; the selection card marks matching tags. Informational only. |
| `allow_library` | `false` | Derived from `hero_sources` (true unless `adventure`); kept for older readers. |
| `allow_portrait_redraw` | `false` | Library heroes may get their portrait redrawn (section 5.5). |
| `stat_rules` | `null` | Limits for library characters (section 5.3). |
| `library_kit` | empty | `{inventory: [item_id], equipment: {slot: item_id}}`: what library characters start with. |
| `roster_version` | `2` | Marks the roster model. |

### 3.2 Manifest (`.adv` / `.adz`)

Format 1.6.0 (`docs/specs/adventure_format.md`): `character_presets` (full character sheets) and
`character_selection` live in the `adventure` block; the top-level `protagonist` block is kept as
a copy of the preselected character for older readers. Character portraits are stored in
`assets/`. Export, import, cloning and the manifest applier go through
`engine/characters/transfer.py` and `manifest_apply/roster_apply.py`; the applier keeps stored
portraits of characters with the same id, and a manifest without character keys leaves the stored
roster unchanged. A 1.5.0 file (protagonist, item-free presets, `starting_kit_extras`) imports
through `upgrade_legacy_roster`. Every character's starting items (and the library kit) are held
in the `INVENTORY` location.

The `.twe` bundle stays the exchange format for a single character (section 6.3).

### 3.3 Editor

**Protagonist page** (nav "Protagonist", `components/editor/pages/ProtagonistPage.vue`, title
"Characters"): a tile per character (portrait, name, role, a "Preselected" mark) and a "New
character" tile (asks for a name, stores the character at once and opens it). Without any
character a danger notice says that the adventure cannot be started. Below, one draft saved
through the save bar: the **Selection** card (mode, preselected character, known tags) and
**Players' own characters** (`LibraryHeroSettings.vue`: allow, stat rules, portrait redraw, and
the library kit's inventory and equipment). Saves use `PUT /api/adventures/{template_id}/editor/heroes`
(`editing/hero_cast_routes.py`, `{presets, selection}`, both optional), which also moves the
items the characters start with into `INVENTORY` and puts items no character carries any more
back into the start scene (`editing/roster_item_sync.py`).

**Character page** (route `adventure-editor-hero`, `/adventures/{id}/editor/heroes/{hero_id}`,
`components/editor/pages/CharacterDetailPage.vue`): breadcrumb, previous / next, `.twe` import and
export of this character, and tabs in `?panel=`: **General** (the AI generator, profile, portrait,
tags, voice, delete), **Stats** (vitals, attributes, EXP), **Equipment**, **Inventory** (both can
create a new item for a slot or row), **Combat** (special attacks and talents) and **Triggers**
(HP and status change). Stats, Equipment, Inventory and Combat are hidden in chat mode. The
character is one draft saved through the save bar; the combat editors also save on their own
(they check their scripts, `PUT .../editor/special-actions` with `target_id` and
`PUT .../editor/talents` with `character_id`). Portraits use the protagonist visual endpoints
(regenerate, upload, suggest prompt) with `target_id` = character id
(`editing/hero_preset_target.py`); unsaved changes must be saved before a portrait can be drawn.
Every other editor write for the protagonist (entity update, AI fix patches, item renames and
deletes) names the character with `target_id`; without one it means the preselected character.
The Triggers page shows a "Characters" group with one node per character.

---

## 4. Starting items

- Each character starts with its own `starting_inventory` and `starting_equipment`; a library
  character starts with `character_selection.library_kit`; the Ghost starts with nothing.
- An item is either carried or equipped, never both.
- Starting items are template world items held in `INVENTORY`. At session start the chosen
  hero's items stay there; every other character's item in `INVENTORY` moves to `__DESTROYED__`,
  so each item stays in exactly one holder (`ItemMover` rule, `engine/characters/hero_kit.py`).
- Assigning an item in the editor moves it on save: an item newly given to a character, NPC or
  container leaves the NPC, container or characters that held it
  (`editing/entity_update/item_holders.py`). Characters and the library kit may share an item,
  because only one of them is played. Saving without new items takes nothing from anybody.
- The item pickers (`components/editor/items/ItemAssignPicker.vue`, used for characters, the
  library kit, NPC inventories and container contents) show who holds each item or where it
  lies, offer "Unassigned only", and ask before an item is taken from its holder. **Give a copy**
  clones the item at once (`POST .../editor/entity/{id}/clone`) and puts the copy into the draft;
  the copy has its own ID, so locks, quests and scripts that name the original do not accept it.
  Containers cannot be copied here, because a copy would list the same contents again.
- Validator (`core/world_validation/heroes.py`): `no_characters` (error, roster payloads that offer
  prepared characters; an adventure played with own characters only needs none), and
  `character_item_missing` for an item id no object has (location `character:<id>`). The
  `INVENTORY` holders are the items of all characters; the progression check counts only the
  items **every** playable hero starts with: the prepared characters' unless `hero_sources` is
  `library`, plus the library kit when own characters are offered. With own characters offered,
  `literal_hero_name` warns even for a single prepared character.

---

## 5. Session start

### 5.1 Flow

`GET /api/adventures/{template_id}/heroes` (owner or published adventure, else `404`,
`hero_routes.py`, `hero_choice.hero_choices`) returns `{hero_sources, mode, ask, can_create,
default_hero_id, known_tags, allow_library, portrait_redraw, can_draw_portrait, playable,
no_characters_message,
heroes: [cards], ui_theme, adventure_tone}`. The cards are the prepared characters (none with
`hero_sources: library`, only the preselected one in `fixed` mode) followed by the player's
library characters (with own characters offered). `ask` tells the client to open the selection:
always when own characters are offered (the player may create one), else with more than one
prepared card or when the adventure is not playable. `can_create` offers a new character;
`can_draw_portrait` (own characters offered and image generation ready) lets it get a portrait.
`playable` is false when an adventure that offers prepared characters has none; the prepared
cards then hold the Ghost (`source: "ghost"`). An adventure played with own characters only is
always playable and never offers the Ghost.

`POST /api/adventures/{template_id}/sessions/start` takes `{"hero_id": "MIRA"}`
(`hero_choice.resolve_hero_id`): missing = the preselected character; `fixed` mode ignores the id;
an id the adventure does not offer answers `400`. Without any character the start answers `409`
with a message saying so, unless `hero_id` is `GHOST`; `GHOST` is refused (`400`) while the
adventure has characters or plays own characters only. With `hero_sources: library` a start
without a `library:<id>` hero answers `409` (`HeroChoiceRequiredError`: "choose or create one
from the adventure list"), and a prepared character's id `400`. `session_starter` builds the session `Avatar` from the chosen sheet
(`roster.sheet_to_session_avatar`), hands out its items and removes the other characters' items
(section 4). The chosen hero is stored in `entity_states["__hero__"] = {id, name, role}` (part of
every checkpoint). The first session of a new adventure (`session_materializer.py`) uses the
preselected character, or the Ghost without one.

The portal (`composables/useHeroSelection.ts`) opens the selection screen when `ask` is true and
otherwise starts with the preselected character. An adventure that is not playable opens with the
title "No playable character", the message and the Ghost card. The screen has steps:

- **Kind** (`HeroSourceNav.vue`): a column of up to three large buttons left of the heroes,
  "Prepared heroes" (count; not with `hero_sources: library`), "My characters" (only while the
  player has own characters) and "Create a new hero" (with own characters allowed). A click
  switches the view beside it; there is no separate step to go back to. The screen opens on the
  prepared heroes, else on the first way on offer. With only one way the column is left out
  (`hero_sources: adventure` shows just the prepared heroes, `library` without own characters
  just the new character). On narrow screens the column becomes a row above the view.
- **Prepared heroes** / **Your characters**: the hero grid of that kind. The back arrow (or Esc)
  leaves a hero's Details view.
- **Create your hero** (`HeroCreateStep.vue`): name (optional), a description with "Suggest an
  idea" / "Improve description", "Fit the hero to this adventure" (on by default) and "Generate
  hero" (profile and stats, small model) via `POST /{template_id}/heroes/generate` and
  `/heroes/idea`. These need the adventure to offer own characters (else `403`) and use only
  what a player may know: title, tone and teaser (`sheet_generator.player_setting`, no plot, no
  rules), the adventure's language and known tags. The result shows as a hero card. With
  `can_draw_portrait`, the card is followed by the portrait quality ("Standard" = simple image
  model, default; "High quality" = advanced image model) and "Draw a portrait". The portrait is
  drawn from the unsaved sheet as a draft and shown on the card at once; the player keeps it,
  draws again or removes it (`new_hero_portrait.py`, `characters/portrait_drafts.py`):
  - `POST /{template_id}/heroes/portrait {sheet: {name, role, appearance, description}, quality,
    replace}` draws a draft in the adventure's `selected_image_styles` into
    `data/characters/<user_id>/drafts/` and deletes `replace` (the previous draft); `403`
    without own characters, `400` without image generation. Drafts older than a day are pruned.
  - `POST /{template_id}/heroes/portrait/keep {character_id, profile_image}` moves the draft onto
    the player's own library character (`404` for another player's character or a missing draft).
  - `POST /{template_id}/heroes/portrait/discard {profile_image}` (`204`) deletes a draft;
    only files in the player's own drafts folder are touched. The step discards its draft when
    it closes.

  "Create and play" saves the hero to "My characters" (`POST /api/characters`), keeps the drawn
  portrait and starts with `library:<id>`. The button shows "Saving hero..." and "Starting...";
  a portrait that cannot be kept is reported and the hero starts without one. The session-only
  portrait redraw is not offered for a new hero.

A back arrow in the title (or Esc) returns to the previous step. Every failed start is shown as a
toast (portal, adventure generator) or inline (setup wizard). The screen
(`components/portal/HeroSelectModal.vue`, `HeroPickCard.vue`, `HeroDetailView.vue`, styles
`skins/heroSelect.css`) wears the adventure's dialog skin: the endpoint also returns `ui_theme`
and `adventure_tone`, resolved like the play view's "Auto" skin, since no session skin exists
yet. Each hero is a poster tile like the character sheet's Hero tab (portrait, name, role, tags,
teaser; no backstory). Tile size follows the hero count: one or two heroes get wide posters,
three fill the dialog's height, four and more shrink into rows. Clicking a tile selects the hero
(double-click plays it); its **Details** button selects it and opens the detail view in place of
the tiles: portrait, identity, vitals and attributes, backstory, goal, personality, starting items
(worn ones with their slot, picture and description) and talents and special actions with their
cost. The footer's Play button stays available there; the back arrow or Esc returns to the tiles.
The screen fills the whole view; its footer holds only the buttons (and the portrait redraw
option for own characters), the vitals and attributes are in the detail view. Arrow keys move the
selection, Enter starts, Esc goes back or closes. The new character preview (`HeroCreateStep`)
uses the same detail view.

For the detail view every `/heroes` card also carries `goal`, `personality` (the sheet's
`character` text), `appearance`, `talents` and `special_actions` (`{name, description, cost,
cost_type, max_uses}`, `characters/hero_details.py`) and `items` (`{id, name, description,
image_url, item_type, slot}`): a prepared character's own starting items, the library kit for a
library character, none for the Ghost; ids the adventure lacks are left out
(`api/routes/adventures/hero_card_items.py`).

### 5.2 Selection screen

Cards with portrait, name, role, teaser and tags (matching `known_tags` highlighted); vitals and
attributes in the Details view.

**Phase 3 as built:** with own characters offered the `/heroes` cards also include the player's library
characters (id `library:<character id>`, `source: "library"`, last changed first) with the
**effective** values after clamping, `adjusted` (`{field: original value}`) and
`unavailable_talents` (names). Such a card is marked "Your character", says "Stats adjusted to
this adventure's limits" when `adjusted` is not empty and lists the left-out talents; the footer
shows a clamped value with the original struck through. The response's `portrait_redraw` is true
when `allow_portrait_redraw` is on and image generation is configured for the player; then a
library hero offers the checkbox "Redraw portrait in this adventure's style". With library
characters on offer the selection opens without presets too. The start request carries
`{"hero_id": "library:<id>", "redraw_portrait": true}`; a library id of another user answers
`404`, one in an adventure that offers no own characters `400`. Code: `engine/characters/library_heroes.py`,
`api/routes/adventures/library_hero_flow.py`, `hero_start.py`; the session plays the effective
sheet and copies the library portrait into the session folder. The library character itself is
never changed. A library hero starts with the adventure's `library_kit`. Editor: Protagonist
page, card "Who players can play" (`hero_sources` as Prepared characters / Own characters /
Both); the "Selection" card shows only while prepared characters are offered, the card "Players'
own characters" (`LibraryHeroSettings.vue`: portrait redraw, limits, and the library kit) only
while own characters are. With own characters only, a notice says the characters on the page are
not offered at the start.

### 5.3 Stat rules (clamping)

```json
"stat_rules": {
  "attributes": {"min": 3, "max": 18},
  "attribute_budget": 72,
  "hp": [60, 120], "stamina": [60, 100], "mana": [0, 300]
}
```

Stored in `character_selection.stat_rules`; every part is optional, no part at all is `null`.
Applied to library characters only (presets are authored for the adventure):

1. Each attribute is clamped to `min`/`max` (`armor_class` included).
2. With `attribute_budget`, a sum above the budget is reduced proportionally (rounded down, never
   below `min`).
3. Vitals are clamped to their ranges.

Clamping happens in `engine/characters/stat_rules.py` and builds an effective copy for the
selection card and the session; the library character itself is never changed. In `story` and
`chat` mode `stat_rules` are applied the same way, they just matter less.

### 5.4 Talents of library characters

Talent scripts may reference IDs the adventure does not have. A library talent is left out when
its `on_use_script` or `unlock_guard_expression` does not compile, when an `unlock_required_*`
field names a scene, item or NPC the adventure lacks, or when its script or guard quotes an
id-like string (upper case, at least three characters, e.g. `"OLD_KEY"`) that is no id of the
adventure (scenes, entities, quests, awards, sequences, cut-scenes, presets; the talent's own id
is fine). The last check is a heuristic, so library talents keep upper-case string literals for
ids. The selection card lists left-out talents as "Not available here".

Library talents and special attacks are edited on the "My characters" Combat tab (section 6.4)
without unlock conditions, since those name entities of one adventure; `create` and `update`
reject a sheet whose talent or special-attack scripts or unlock guards do not compile or whose
ids repeat within a list (`api/routes/user_character_skills.py`, the same checks as the
adventure editor's talent and special-action endpoints).

### 5.5 Portrait redraw

With `redraw_portrait: true` (library hero, `allow_portrait_redraw`, image generation configured)
the session start schedules one background image generation
(`api/routes/adventures/portrait_redraw.py`) with the adventure's image style and the hero's
name, role, description and `appearance` (`build_protagonist_image_prompt`). The start does not
wait for it. The result is stored in the session's `visuals/protagonist` folder and set on the
session `Avatar` and the session's asset snapshot only; until it is ready the original portrait
is shown. Failures keep the original portrait and are only logged.

---

## 6. Character library

Implemented in phase 2. A player keeps up to 50 heroes of their own outside any adventure.

### 6.1 Model

`UserCharacter` (`backend/models/user_character.py`, table `user_characters`) replaces the
unused legacy `Character` model (`backend/models/character.py`, `backend/api/routes/characters.py`,
both removed; they had no frontend user):

| Column | Content |
| --- | --- |
| `id` | UUID v7; also the sheet's `id` |
| `user_id` | owner (cascade delete) |
| `sheet` | JSON, a `CharacterSheet` (the hero preset shape, `engine/characters/sheet.py`) |
| `image_style` | last style used for the portrait (catalog name/id or free text) |
| timestamps | |

Migration `a7c9e1b3d5f7` creates `user_characters` and drops the legacy `characters` table only
when it is empty; a table with rows is left alone.

### 6.2 API

Routes: `backend/api/routes/user_characters.py` (CRUD, duplicate, `.twe`),
`user_character_portrait.py` (portraits), `user_character_access.py` (owner check). Domain logic:
`backend/engine/characters/library.py`.

| Endpoint | Purpose |
| --- | --- |
| `GET/POST /api/characters` | list (last changed first) / create (`{sheet}`, a name is required; `400` for broken talent or special-attack scripts, section 5.4) |
| `GET/PUT/DELETE /api/characters/{id}` | read / update (same checks as create) / delete (owner only, else `404`) |
| `POST /api/characters/{id}/duplicate` | copy incl. portrait, name gets " (copy)" |
| `POST /api/characters/{id}/portrait/generate` | draw the portrait with `{image_style?, prompt?, use_advanced_model?}` |
| `POST /api/characters/{id}/portrait/suggest-prompt` | AI image prompt from the stored sheet, or `{prompt}` improved; returns `{prompt}`, nothing is stored |
| `POST /api/characters/{id}/portrait/upload` | upload a portrait (Pillow check, PNG/JPEG/WEBP, at most 8 MB) |
| `GET /api/characters/{id}/export` | `.twe` download |
| `POST /api/characters/import` | `.twe` upload, creates a new library character; returns `warnings` |
| `POST /api/characters/generate/sheet` | AI sheet from `{prompt, name, parts?, sheet?}` (section 6.5); nothing is stored |
| `POST /api/characters/generate/field` | AI text for one form field (`{field, prompt, sheet}`); returns `{<field>: value}` |
| `POST /api/characters/from-npc` | Copy an NPC of an own adventure, `{template_id, npc_id}`; returns the card plus `warnings` (section 6.3) |
| `POST /api/characters/generate/idea` | AI description idea, or an improved `{prompt}`; returns `{text}` |

The client never sets `profile_image`: `PUT` keeps the stored portrait, which changes only
through the portrait endpoints, duplicate and import. The style resolves like an adventure's
(`resolve_style_instruction`: catalog entry by name or id, else the text itself). Without a
prompt, the portrait prompt is built from name, role and appearance (or description).

Portraits are stored under `data/characters/<user_id>/<uuid>.<ext>`, built only with
`backend.utils.path_security.safe_data_path`; the user id is the authenticated user's, never
taken from the request. A replaced or deleted portrait is removed only when it lies in that folder.
`MediaEngine.generate_entity_image` takes a `target_dir` for this.

### 6.3 `.twe`

`kind: "protagonist"` bundles carry a `CharacterSheet` in `entity` (without `id` and
`profile_image`; the portrait is the bundle image). Older protagonist bundles import too:
talents and special actions inside `stats` move up, `max_hp` / `max_stamina` / `max_mana`
become the start vitals, and `starting_inventory` / `starting_equipment` are dropped with a
warning (library characters bring no items). In the adventure editor a bundle replaces the
profile, stats, talents and portrait of the character it is imported into and keeps its items
(`entity_transfer_service.import_protagonist_bundle`, `character_id`); the export takes
`?character_id=`. Other bundle kinds are rejected. Format:
`docs/specs/entity_bundle_format.md`.

**Copy from an NPC:** the menu of an NPC on the editor's Characters page has "Copy to My
characters" (`user_character_from_npc.py`, `engine/characters/from_npc.py`). The copy takes the
name, profile texts, voice, maximum vitals, attributes, armor class and portrait (an own file, so
later changes to the NPC do not touch it); the teaser is the shortened description, the tags are
the NPC type and `companion`. The role stays empty, since NPCs have none. Inventory, triggers,
relations and special attacks stay in the adventure, because they name its entities; `warnings`
reports left-out special attacks and a portrait that could not be copied. Only the adventure's
owner can copy, others get `404`.

### 6.4 "My characters" pages

A Workbench page outside the adventure editor, linked from the portal sidebar ("My characters"):

- `/characters` (`views/CharacterLibraryView.vue`, `components/characters/CharacterOverview.vue`):
  "New character" (name prompt) and "Import .twe". Two views, the last one remembered in the
  browser: portrait tiles (`CharacterTile.vue`: the portrait fills the tile, a fade carries name,
  role and tags; hovering or focusing a tile shows `CharacterPreview.vue` beside it, a fixed 3:4
  portrait card whose lower part carries, over a fade, all tags, the vitals and the bio (the
  backstory or else the teaser, cut to 320 characters at a word and to six lines)) and a table (`CharacterTable.vue`: portrait, name and role, tags, vitals,
  attributes, last change; sorted by name or last change). Filters: part of the name and tags a
  character must all carry (`characterFilter.ts`).
- `/characters/:characterId` (`components/characters/CharacterEditor.vue`): laid out like a
  character page of the adventure editor, one tab per part (tab in `?panel=`): **General** (the
  hero form `HeroPresetForm.vue` with AI generation), **Stats** (`ProtagonistStatsPanel.vue`
  without experience) and **Combat** (`CharacterSkillsPanel.vue`: the editor's special attack and
  talent editors in draft mode, without "Starts locked"). There are no equipment, inventory or
  trigger tabs: each adventure's kit equips a library character. The whole sheet is one draft
  saved through the save bar (switching tabs keeps it); problems in the skill lists block the
  save. "Export .twe", "Duplicate", "Delete character"; portrait upload and "Draw" with the style picker
  (`CharacterPortraitModal.vue`: the admin style catalog plus free text, an optional prompt and
  the advanced image model switch). Portrait actions need saved changes first.

State: `composables/useCharacterLibrary.ts`, API: `services/characterLibraryService.ts`.
Adventures with `hero_sources` `library` or `both` offer library characters at session start
(sections 5.1-5.5).
The adventure editor imports and exports `.twe` per character (section 3.3).

### 6.5 AI character generation

Every character form (library characters and the editor's characters) starts with a **Generate
with AI** block (`components/characters/CharacterGenerator.vue`, collapsible, open only while the
character has no role and no description; in the editor with the switch "Use the adventure's setting"): the author describes the character, "Suggest an
idea" / "Improve description" writes or enriches that text, and "Generate" fills the draft. In
the editor the author picks the parts: **Profile** (name, kept when the form has one, role,
teaser, description, goal, personality, appearance keywords, tags), **Stats** (vitals and
attributes), **Equipment & inventory** and **Combat** (special attacks and talents); chat-mode
adventures offer the profile only. Library characters offer **Profile**, **Stats** and
**Combat** (no items: they never carry any). Filled
parts are replaced only after a confirmation; nothing is stored until the save bar saves. Id,
portrait and voice stay. While a request runs, the form's fields are locked; a click on the
portrait shows it in full size.

Name, role, teaser, description, goal, personality, appearance and tags each have an AI button
of their own (`composables/useCharacterFieldGenerator.ts`, `engine/characters/field_generator.py`):
an empty field is written, a filled one is rewritten after a confirmation. The request
(`POST /api/characters/generate/field`, in the editor `POST .../editor/heroes/generate-field`)
carries `field`, the form's `sheet`, the block's description as `prompt` and, in the editor,
`use_setting`; the answer holds only that field (`502` when the model returns nothing usable).

All tasks run on the small model and store nothing (`engine/characters/sheet_generator.py`:
`CharacterDraftSchema` for profile and stats; `sheet_parts.py`: `CharacterItemsDraft` and
`CharacterCombatDraft`; `api/routes/character_generation_flow.py`). The request carries `parts`
and the form's current `sheet`; stats alone are balanced for the character the form holds, and
items and combat build on the (generated or current) profile. Items are picked from the
adventure's carriable objects (`WEAPON`, `WEARABLE`, `CONSUMABLE`, `KEY`, `READABLE`, quest items
excluded); ids the model invents or puts into a slot they do not fit are dropped. The response
holds only the keys of the requested parts. Without a configured model the endpoints answer
`400`. Inside an adventure (`POST /api/adventures/{template_id}/editor/heroes/generate` and
`.../heroes/idea`, owner only, `editing/hero_generate_routes.py`) the texts use the adventure's
language and prefer its known tags; the switch **Use the adventure's setting** (`use_setting`,
default on) adds title, tone, teaser, plot and world rules, so the character fits the world.
Library characters have no setting, use the language of the description and ignore `items`;
their combat skills are built from the character alone.

The "Draw a portrait" dialog of a library character has the same help for the image prompt:
"Suggest prompt" writes one from the saved sheet (name, role, description, appearance
keywords), "Improve prompt" rewrites the text in the field (`user_character_portrait_prompt.py`,
the editor's visual suggest / enhance prompts). Hero presets in the editor already have this in
the editor's portrait dialog.

---

## 7. Scripting: the chosen hero

Scripts never refer to a character id. `tw.player` already reads the session avatar, so it
always means the chosen hero. New read-only members (`backend/engine/scripting/context.py`,
`PlayerProxy`; split into a mixin module if the file grows):

| Member | Value |
| --- | --- |
| `tw.player.role` | `role` |
| `tw.player.description` | `description` |
| `tw.player.goal` | `goal` |
| `tw.player.personality` | `character` |
| `tw.player.appearance` | `appearance` |
| `tw.player.tags` | list of tags |
| `tw.player.has_tag(tag) -> bool` | case-insensitive |
| `tw.player.attributes` | dict of the six attributes (effective values, incl. `set_stat` changes in the same script) |
| `tw.player.max_hp`, `max_mana`, `max_stamina` | maxima |
| `tw.player.talents` | `[{"id", "name"}]` of the hero's available talents |
| `tw.player.has_talent(id_or_name) -> bool` | case-insensitive |

They work in scripts and guard expressions:

```python
if tw.player.has_tag("mage"):
    tw.story.say("The runes on the door glow as you approach.")
elif tw.player.get_stat("strength") >= 15:
    tw.story.say("You could probably force this door.")
```

Profile fields stay read-only (renaming the hero mid-game is out of scope).

---

## 8. `{hero}` placeholders

Author texts written for "the hero" use placeholders, filled from the session hero:

| Placeholder | Value |
| --- | --- |
| `{hero}` | name |
| `{hero_role}` | role |

Filled by `engine/characters/hero_text.fill_hero(text, avatar)` wherever the text reaches the
player or the LLM: `plot`, `rules`, `intro_text`, `completed_condition`, `gameover_condition`,
quest titles, descriptions, goals and impacts (filled at session start), cut-scene titles and
passages (filled when shown, from `__hero__`). Sequence descriptions are not filled yet. Unknown `{...}` stay as
they are. Template data keeps the placeholders.

Validator: in `choose` mode, a warning when one of these texts contains the literal name of a
preset (it would read wrong for the others).

---

## 9. LLM prompts

- Both passes already get the character sheet in CURRENT STATE; add `role`, personality and
  `tags` there.
- The static GM prompt states: refer to the hero only by the avatar's name; the plot's `{hero}`
  is the same person.
- World generation (`WORLD_GENERATION_SYSTEM_PROMPT`, `world_schemas.py`,
  `world_hero_schema.py`): the generated `protagonist` (with optional `tags` / `teaser`) becomes
  the first character. Only when the story idea asks for a choice of heroes, the generator adds
  1-3 `character_presets` (`HeroPresetSchema`: profile, tags, stats, talents, special actions,
  their own `starting_inventory` / `starting_equipment` and triggers) and `character_selection`
  (`HeroSelectionSchema`); both are null otherwise. The manifest applier turns the result into
  the roster (`roster_apply.persist_roster`) and holds every character's items in `INVENTORY`.

---

## 10. Blueprint (World-Builder)

- The first `[Protagonist]` block is the first character (id `HERO`). Every further
  `[Protagonist]` block, and every `[Hero: ID] Name` block, is another character in
  `character_presets` (`blueprint/hero_field_specs.py`, `hero_blocks.py`). Keys `tags` and
  `teaser` on every hero.
- Each `[Hero]` block (and further `[Protagonist]` blocks) has its own starting items:
  `inventory`, `weapon`, `offhand`, `armor`, and the hooks `on_hp_change`, `on_status_change`.
- `[World]` keys: `hero_selection` (`fixed` / `choose`; several heroes imply `choose`),
  `default_hero`, `hero_sources` (`adventure` / `library` / `both`, also `prepared` / `own`),
  `library_heroes` (yes/no, yes = `both`), `portrait_redraw` (yes/no), `hero_tags`
  (= `known_tags`), stat rule keys `hero_attributes` (`3-18`), `hero_budget`, `hero_hp`,
  `hero_stamina`, `hero_mana` (`60-120`).
- `[Kit]` with `inventory`, `weapon`, `offhand`, `armor` sets the first character's items
  (`inventory` / `equipment` keys on the `[Protagonist]` block keep working; `[Kit]` wins). Its
  old `extra: <tag> -> ITEMS` key is an error: every hero lists its own items.
- Region mode ignores `[Hero]` and `[Kit]` like `[Protagonist]`.

## 11. Phases

1. **Presets & selection** *(done)*: hybrid columns (replaced in phase 5), `CharacterSheet`,
   starting kit tag extras (removed in phase 5), `choose` mode, selection screen, `{hero}` placeholders, new `tw.player` members,
   manifest import/export, editor panel.
2. **Character library** *(done)*: `UserCharacter`, API, My Characters page with the editor and style
   picker, `.twe`.
3. **Library heroes in adventures** *(done)*: `allow_library`, `stat_rules` clamping, talent filtering,
   portrait redraw at session start.
4. **Generation** *(done)*: World-Builder schemas, prompts and blueprint for several presets and the kit.
5. **Characters** *(done)*: every hero is a full character with its own items, combat and
   triggers (roster, migration `c2e4a6b8d0f1`, format 1.6.0); kit extras removed; library kit;
   Ghost and the `no_characters` error; editor tiles and character pages with per-part AI
   generation.

## 12. Change checklist (AGENTS.md rule 5)

Each phase reports every item as updated / not affected:

1. World generation schemas and prompts (`world_schemas.py`, `prompts.py`,
   `world_scripting_prompt.py` `TW_API_REFERENCE`, `world_prompt_builder.py`).
2. Blueprint (`field_specs.py`, `parser.py`, `converters.py`, `prompt.py`).
3. Manifest import/export (`manifest_apply/roster_apply.py`, `adventure_importer.py`,
   `adventure_import_support.py`, `adventure_exporter.py`, `entity_bundle.py`), round-trip test.
4. Editor AI fix (`world_builder_prompts.py`, `validators_prompts.py`, `ai_fix_*.py`).
5. Validators (`core/world_validation/`, `script_validator.py`).
6. Docs: `adventure_format.md` (2.2), `entity_bundle_format.md`, `scripting_engine.md`,
   `world-builder-syntax.md`, `world-builder-blueprint-manual.md`, affected skills, then
   `scripts/bundle_skill.py`.
7. `frontend/src/utils/twScriptApiDefinitions.ts`.
8. Tests: sheet → session avatar, each character's items and removal of the others' items, clamping,
   library ownership (`test_session_ownership.py` style), path security for portraits
   (`tests/test_security_hardening.py`), manifest and `.twe` compatibility, `tw.player` members.

## 13. Out of scope

- Anything flowing back from a session into the library (XP, items, unlocked talents, a
  "save hero to library" button).
- Several heroes playing at once (companions cover the party).
- Changing the hero's profile during a session.
- Sharing library characters between users other than by `.twe` files.
