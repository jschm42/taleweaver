# Day and Night Images of Scenes

Status: implemented (issue #196, step 1).

A scene can have its own image for dawn, dusk and night. The normal scene image is the day image
and the fallback for every missing one, so existing adventures look and cost the same as before.
Images are only drawn when the author asks for them.

Scripting API: [scripting_engine.md](../scripting_engine.md#twscene).

## Phases of the day

`engine/rules/day_phase.py` is the one definition for the prompt, the clock widgets and the
images:

| Phase | Begins (default) |
| --- | --- |
| `dawn` | 05:00 |
| `day` | 07:00 |
| `dusk` | 18:00 |
| `night` | 20:00 |

`time_config.day_phases` moves the borders (`{"dawn": "06:30", "night": "18:00", ...}`; missing
entries keep their default). The four must follow each other within one day; `night` may begin
after midnight. Values out of order are ignored as a whole. Editor: Time page, *Times of day*.

`session_day_phase` returns no phase without a running clock (`clock_enabled`, feature module
`clock`) or in a time system that counts units. The day-and-time clock is stored as `calendar` or,
by the editor, as `relative`; both have phases.

* Prompt: `CURRENT GAME TIME: Day 3, 22:10 (night)` in the CURRENT STATE block of both passes.
* Client: the character sheet carries `day_phase`.

## Data

* `WorldScene.image_variants` (JSON, nullable; migration `b8d0f2a4c6e9`):
  `{"dawn": url, "dusk": url, "night": url}`, each optional. `normalize_variants` drops unknown
  keys and returns `None` when nothing is left.
* Session: `entity_states["__scene_images__"]` = `{SCENE_ID: phase}`, the script overrides. Part
  of every checkpoint.
* The images travel like the day image: session start, copies, imports and later regions copy the
  files into the session; `.adz` files hold them in `assets/`; a cloned adventure points at its own
  copies; applying a manifest again and resetting the world keep them.
* A generated room that takes over its origin's image takes over the variants too.

## Which image is shown

`sessions/scene_images.py` picks it for every view (background, travel overlay, exit tiles, map):

1. An image generated for the scene in this session.
2. The variant a script fixed.
3. The variant of the current phase.
4. `image_url`.

The turn's `state` event is sent before the narration and the final event after the clock tick, so
a phase that begins with this message shows right after the narration. In the same scene the
client cross-fades to the new image once it has loaded; a scene change swaps it at once.

## Scripts

`tw.scene.set_image_variant("night", scene_id=None)` records `ScriptChangeset.scene_image_ops`;
every changeset applier replays them with `apply_scene_image_ops`. `"day"` fixes the day image,
`"auto"` follows the clock again. Works without a clock.

## Feature module

`scene_variants` in the [feature registry](feature_modules.md): `auto` is on as soon as a scene has
a variant, `off` always shows the day image. It adds no Pass 1 field and no prompt block.

## Authoring

* Scene page: *Dawn, dusk and night images* (draw, upload, remove).
* Regions page: **Draw night images** draws the missing night images of one region, one after the
  other, after a confirmation with the number of images. The first error ends the run.
* Endpoints (`editing/scene_variant_routes.py`): `POST` / `DELETE
  .../editor/scenes/{scene_id}/image-variants/{phase}` and `POST .../{phase}/upload`.
* The prompt is the scene's default prompt plus `prompts.SCENE_IMAGE_PHASE_PROMPTS[phase]`, with
  the adventure's style and tone and the scene model quality of the server settings.
* Validator: `scene_variants_without_clock` (warning).
* The World-Builder and blueprints do not write variants, just as they write no image URLs.

## Later

Step 2 of the issue: derive a variant from the day image, once an image-editing provider is
connected. Until then a variant is a new drawing and its details can differ from the day image.
