# Selectable Protagonists & Character Library

Status: implemented (phases 1-4: presets and selection, character library, library heroes in adventures, generation).

Today an adventure has exactly one protagonist. With this feature the player **picks one hero
when a session starts**: one of the adventure's presets, or a character from their own
**character library**. Only one hero plays per session; companions stay a separate feature.
The chosen hero gets the adventure's **starting kit** (inventory and equipment).

The library and its **character editor** live outside the adventure editor, so players build
characters once and bring them into any adventure that allows it.

---

## 1. Concepts

| Term | Meaning |
| --- | --- |
| **Character sheet** | Who the hero is: profile, portrait, voice, vitals, attributes, talents, tags. No items. One schema (`CharacterSheet`) for presets, the library and `.twe`. |
| **Preset** | A character sheet shipped with an adventure (`character_presets`). |
| **Library character** | A character sheet owned by a user (`UserCharacter`), usable in every adventure with `allow_library`. |
| **Starting kit** | What the hero starts with. Belongs to the adventure: one default kit plus optional extras per tag. |
| **Session hero** | The `Avatar` row of a session, built from the chosen sheet + the kit at session start. |

Splitting identity (sheet) from equipment (kit) is the core of the design: item IDs only exist
inside one adventure, so they never travel with a character.

---

## 2. Character sheet (`CharacterSheet`)

Pydantic schema in `backend/engine/characters/sheet.py`, used by presets, `UserCharacter`,
`.twe` and the session start.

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
  "special_actions": []
}
```

| Field | Rules |
| --- | --- |
| `id` | Presets: upper case `A-Z 0-9 _`, max 40, unique in the adventure. Library: UUID (not shown to authors). |
| `name` | Required, max 100. |
| `teaser` | One line for the selection card, max 160. |
| `description`, `goal`, `character` | As on today's protagonist (max 1000 each). |
| `appearance` | English image keywords, max 100. |
| `profile_image` | `assets/...` in `.adz` / `.twe`, `/data/...` in the database. |
| `voice` | Voice-list id or `custom:<ElevenLabs id>`, as today. |
| `tags` | 0-12 tags, each `^[a-z0-9_-]{1,32}$`, stored lower case and unique. Scripts and kits branch on them (section 7). |
| vitals | `hp`, `stamina`, `mana` (start = max). |
| attributes | `strength`, `dexterity`, `intelligence`, `wisdom`, `charisma`, `armor_class` (1-99). |
| `talents`, `special_actions` | Same shape as today (`engine/rules/talents.py`). |

No `starting_inventory` / `starting_equipment`: those belong to the kit.

---

## 3. Adventure data

### 3.1 Hybrid storage

The template `Avatar` row stays as it is and is the **default hero** (id `HERO`); its
`starting_inventory` / `starting_equipment` are the **default kit** every hero gets. About 25
code paths read the template avatar, so it is not moved into JSON. Only the additions are new
JSON columns on `AdventureTemplate` (migration `f3b5d7e9a1c2`):

| Column | Content |
| --- | --- |
| `character_presets` | Additional heroes, max 8 (`engine/characters/presets.normalize_presets`, sheet fields in section 2). Ids are upper case; `HERO` is reserved. |
| `character_selection` | `{mode, default_hero_id, known_tags, default_tags, default_teaser}` |
| `starting_kit_extras` | `[{tag, inventory: [item_id], equipment: {slot: item_id}}]` |

`character_selection`:

| Field | Default | Meaning |
| --- | --- | --- |
| `mode` | `fixed` | `fixed`: no selection screen, the default hero plays (old behavior). `choose`: the player picks. Without presets the mode is always `fixed`. |
| `default_hero_id` | `HERO` | Hero for `fixed` mode and the preselected card. |
| `known_tags` | `[]` | Tags the adventure reacts to. The editor suggests them; the selection card marks matching tags. Informational only. |
| `default_tags` | `[]` | Tags of the default hero (the template avatar has no tag field). |
| `default_teaser` | `""` | Teaser line of the default hero on the selection card. |

Phase 3 added `allow_library` (default `false`), `allow_portrait_redraw` (default `false`) and `stat_rules` (default `null`, section 5.3) to `character_selection`; like the other keys they travel with the manifest and the editor save.

No data migration is needed: templates without the new columns play as before.

### 3.2 Manifest (`.adv` / `.adz`)

The three keys live in the `adventure` block, like `cutscenes` (spec version unchanged; a
manifest without them imports as a fixed-hero adventure). Preset portraits are stored in
`assets/` like every other image. Export, import, cloning and the manifest applier go through
`engine/characters/transfer.py`; the applier keeps stored portraits of presets with the same id,
and keys the manifest lacks leave the stored values unchanged.

The `.twe` bundle stays the exchange format for single library characters (section 6.3).

### 3.3 Editor

Protagonist page, panel **Selectable heroes** (`components/editor/protagonist/heroes/`): the mode,
preselected hero, the protagonist's tags and teaser, known tags, the preset list and the kit
extras; saved through the save bar with `PUT /api/adventures/{template_id}/editor/heroes`
(`editing/hero_cast_routes.py`, all three parts optional). A preset card opens the hero's own
page (route `adventure-editor-hero`, `/adventures/{id}/editor/heroes/{hero_id}`,
`components/editor/pages/HeroDetailPage.vue`) with breadcrumb, previous / next, the hero form,
its own save bar and delete; it saves only `presets`. "New hero" asks for a name, stores the
preset at once and opens its page. Preset portraits use the protagonist visual endpoints
(regenerate, upload, suggest prompt) with `target_id` = preset id
(`editing/hero_preset_target.py`); the draw dialog shows the preset's description and
appearance, and unsaved changes must be saved before a portrait can be drawn.

---

## 4. Starting kit

- The default kit (`inventory`, `equipment`) always applies.
- `extras` apply in list order when the hero has the entry's `tag`. Their inventory items are
  added; an equipment slot already filled by the default kit or an earlier extra is left alone
  (the validator warns about such collisions).
- An item is either carried or equipped, never both (existing rule).
- Kit items are template world items held by the player. Every extra item in the `INVENTORY`
  location that the chosen hero does **not** receive is moved to `__DESTROYED__` at session
  start; a granted extra placed elsewhere in the world moves to `INVENTORY`, so each item stays
  in exactly one holder (`ItemMover` rule, `engine/characters/hero_kit.py`). Default-kit items
  are never touched.
- Validator: every kit item exists, no item appears in two kit entries, tags of `extras` should
  appear in `known_tags` (warning).

---

## 5. Session start

### 5.1 Flow

1. The client asks `GET /api/adventures/{template_id}/characters/choices`, which returns presets
   and (with `allow_library`) the user's library characters, each with the **effective** sheet
   after clamping and a list of the clamped fields.
2. In `choose` mode the start dialog shows the selection screen; in `fixed` mode it is skipped.
3. The start request carries `hero: {source: "preset" | "library", id, redraw_portrait: bool}`.
   Missing `hero` = the default preset (old clients, `fixed` mode).
4. `session_starter._build_session_avatar` builds the session `Avatar` from the effective sheet
   and the kit (section 4), then removes the kit items that were not granted.
5. `GameSession.hero` (JSON) stores `{source, id, name}` for display and session export.

A library `id` is loaded with `user_id == current_user.id`; another user's character answers
`404` (same rule as session ownership).

**Phase 1 as built:** `GET /api/adventures/{template_id}/heroes` (owner or published adventure,
else `404`) returns `{mode, default_hero_id, known_tags, heroes: [cards]}`. The start request
body carries `{"hero_id": "MIRA"}`; missing = the default hero, an id the adventure does not
offer answers `400`, and `fixed` mode ignores it. The chosen hero is stored in
`entity_states["__hero__"] = {id, name, role}` (part of every checkpoint) instead of a
`GameSession` column. The portal skips the selection screen when fewer than two heroes are offered.
The screen (`components/portal/HeroSelectModal.vue`, `HeroPickCard.vue`, styles
`skins/heroSelect.css`) wears the adventure's dialog skin: the endpoint also returns `ui_theme`
and `adventure_tone`, resolved like the play view's "Auto" skin, since no session skin exists
yet. Each hero is a poster like the character sheet's Hero tab (portrait, name, role, tags,
teaser, backstory). Card size follows the hero count: one or two heroes get wide posters
(portrait left, backstory right), three fill the dialog's height, four and more shrink into
rows with a shorter backstory. The footer shows the selected hero's vitals and attributes.
Arrow keys move the selection, Enter starts, Esc closes.

### 5.2 Selection screen

Cards with portrait, name, role, teaser, tags (matching `known_tags` highlighted) and the footer
with the selected hero's vitals and attributes.

**Phase 3 as built:** with `allow_library` the `/heroes` cards also include the player's library
characters (id `library:<character id>`, `source: "library"`, last changed first) with the
**effective** values after clamping, `adjusted` (`{field: original value}`) and
`unavailable_talents` (names). Such a card is marked "Your character", says "Stats adjusted to
this adventure's limits" when `adjusted` is not empty and lists the left-out talents; the footer
shows a clamped value with the original struck through. The response's `portrait_redraw` is true
when `allow_portrait_redraw` is on and image generation is configured for the player; then a
library hero offers the checkbox "Redraw portrait in this adventure's style". With library
characters on offer, `choose` mode works without presets too. The start request carries
`{"hero_id": "library:<id>", "redraw_portrait": true}`; a library id of another user answers
`404`, one in an adventure without `allow_library` `400`. Code: `engine/characters/library_heroes.py`,
`api/routes/adventures/library_hero_flow.py`, `hero_start.py`; the session plays the effective
sheet and copies the library portrait into the session folder. The library character itself is
never changed. Editor: Protagonist page, "Selectable heroes", card "Players' own characters"
(`LibraryHeroSettings.vue`).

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
| `GET/POST /api/characters` | list (last changed first) / create (`{sheet}`, a name is required) |
| `GET/PUT/DELETE /api/characters/{id}` | read / update / delete (owner only, else `404`) |
| `POST /api/characters/{id}/duplicate` | copy incl. portrait, name gets " (copy)" |
| `POST /api/characters/{id}/portrait/generate` | draw the portrait with `{image_style?, prompt?, use_advanced_model?}` |
| `POST /api/characters/{id}/portrait/suggest-prompt` | AI image prompt from the stored sheet, or `{prompt}` improved; returns `{prompt}`, nothing is stored |
| `POST /api/characters/{id}/portrait/upload` | upload a portrait (Pillow check, PNG/JPEG/WEBP, at most 8 MB) |
| `GET /api/characters/{id}/export` | `.twe` download |
| `POST /api/characters/import` | `.twe` upload, creates a new library character; returns `warnings` |
| `POST /api/characters/generate/sheet` | AI sheet from `{prompt, name}` (section 6.5); nothing is stored |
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
warning (an adventure's starting kit gives the items). Other bundle kinds are rejected. Format:
`docs/specs/entity_bundle_format.md`.

### 6.4 "My characters" pages

A Workbench page outside the adventure editor, linked from the portal sidebar ("My characters"):

- `/characters` (`views/CharacterLibraryView.vue`, `components/characters/CharacterOverview.vue`):
  cards with portrait, role, teaser and tags; "New character" (name prompt) and "Import .twe".
- `/characters/:characterId` (`components/characters/CharacterEditor.vue`): the hero form of the
  adventure editor (`HeroPresetForm.vue`) as a draft saved through the save bar; "Export .twe",
  "Duplicate", "Delete character"; portrait upload and "Draw" with the style picker
  (`CharacterPortraitModal.vue`: the admin style catalog plus free text, an optional prompt and
  the advanced image model switch). Portrait actions need saved changes first.

State: `composables/useCharacterLibrary.ts`, API: `services/characterLibraryService.ts`.
Adventures with `allow_library` offer library characters at session start (sections 5.2-5.5).
The adventure editor's protagonist `.twe` import/export is unchanged.

### 6.5 AI character generation

Every hero form (library characters and the editor's presets) starts with a **Generate with AI**
block (`components/characters/CharacterGenerator.vue`, always in view; on an editor preset with
the switch "Use the adventure's setting"): the author describes the character, "Suggest an idea" / "Improve description"
writes or enriches that text, and "Generate character" fills name (an existing name is kept),
role, teaser, description, goal, personality, appearance keywords, tags, vitals and attributes
into the draft. A filled profile is replaced only after a confirmation; nothing is stored until
the save bar saves. Id, portrait, voice and talents stay. While a request runs, the form's fields are
locked; a click on the portrait shows it in full size.

Both tasks run on the small model (`engine/characters/sheet_generator.py`: `CharacterDraftSchema`,
prompts; `api/routes/character_generation_flow.py`). Without a configured model the endpoints
answer `400`. Inside an adventure (`POST /api/adventures/{template_id}/editor/heroes/generate`
and `.../heroes/idea`, owner only, `editing/hero_generate_routes.py`) the texts use the
adventure's language and prefer its known tags; the switch **Use the adventure's setting**
(`use_setting`, default on) adds title, tone, teaser, plot and world rules, so the character
fits the world. Library characters have no setting and use the language of the description.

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
  `world_hero_schema.py`): the generated `protagonist` stays the default hero and its starting
  items the default kit. Only when the story idea asks for a choice of heroes, the generator adds
  1-3 `character_presets` (`HeroPresetSchema`: profile, tags, stats, talents, no items),
  `character_selection` (`HeroSelectionSchema`) and `starting_kit_extras` (`KitExtraSchema`:
  `{tag, inventory}`); all three are null otherwise, so a regenerated world never wipes stored
  heroes. Kit-extra items start in the `INVENTORY` location (`ObjectPlacement.kit_item_ids` in
  `manifest_apply/`), so the session start can hand them out by tag (section 4).

---

## 10. Blueprint (World-Builder)

- The first `[Protagonist]` block is the default hero (id `HERO`), as before. Every further
  `[Protagonist]` block, and every `[Hero: ID] Name` block, is a preset in `character_presets`
  (`blueprint/hero_field_specs.py`, `hero_blocks.py`). New keys `tags` and `teaser`; on the
  default hero they go to `character_selection.default_tags` / `default_teaser`.
- `[World]` keys: `hero_selection` (`fixed` / `choose`; several heroes imply `choose`),
  `default_hero`, `library_heroes` (yes/no), `portrait_redraw` (yes/no), `hero_tags`
  (= `known_tags`), stat rule keys `hero_attributes` (`3-18`), `hero_budget`, `hero_hp`,
  `hero_stamina`, `hero_mana` (`60-120`).
- Starting kit: `[Kit]` block with `inventory`, `weapon`, `offhand`, `armor` (the default kit)
  and repeated `extra: <tag> -> ITEM_A, ITEM_B` (inventory items only). `inventory` /
  `equipment` keys on the `[Protagonist]` block keep working; `[Kit]` wins.
- Region mode ignores `[Hero]` and `[Kit]` like `[Protagonist]`.

## 11. Phases

1. **Presets & selection** *(done)*: hybrid columns (section 3.1), `CharacterSheet`, starting kit
   tag extras, `choose` mode, selection screen, `{hero}` placeholders, new `tw.player` members,
   manifest import/export, editor panel.
2. **Character library** *(done)*: `UserCharacter`, API, My Characters page with the editor and style
   picker, `.twe`.
3. **Library heroes in adventures** *(done)*: `allow_library`, `stat_rules` clamping, talent filtering,
   portrait redraw at session start.
4. **Generation** *(done)*: World-Builder schemas, prompts and blueprint for several presets and the kit.

## 12. Change checklist (AGENTS.md rule 5)

Each phase reports every item as updated / not affected:

1. World generation schemas and prompts (`world_schemas.py`, `prompts.py`,
   `world_scripting_prompt.py` `TW_API_REFERENCE`, `world_prompt_builder.py`).
2. Blueprint (`field_specs.py`, `parser.py`, `converters.py`, `prompt.py`).
3. Manifest import/export (`manifest_apply/avatar.py`, `adventure_importer.py`,
   `adventure_import_support.py`, `adventure_exporter.py`, `entity_bundle.py`), round-trip test.
4. Editor AI fix (`world_builder_prompts.py`, `validators_prompts.py`, `ai_fix_*.py`).
5. Validators (`core/world_validation/`, `script_validator.py`).
6. Docs: `adventure_format.md` (2.2), `entity_bundle_format.md`, `scripting_engine.md`,
   `world-builder-syntax.md`, `world-builder-blueprint-manual.md`, affected skills, then
   `scripts/bundle_skill.py`.
7. `frontend/src/utils/twScriptApiDefinitions.ts`.
8. Tests: sheet → session avatar, kit extras and removal of ungranted kit items, clamping,
   library ownership (`test_session_ownership.py` style), path security for portraits
   (`tests/test_security_hardening.py`), manifest and `.twe` compatibility, `tw.player` members.

## 13. Out of scope

- Anything flowing back from a session into the library (XP, items, unlocked talents, a
  "save hero to library" button).
- Several heroes playing at once (companions cover the party).
- Changing the hero's profile during a session.
- Sharing library characters between users other than by `.twe` files.
