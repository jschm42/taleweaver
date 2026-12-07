"""Blueprint keys of selectable heroes (spec ``docs/specs/selectable_protagonists.md``, 10).

* ``HERO_PROFILE_KEYS``: who a hero is; shared by ``[Protagonist]`` (the first character,
  ``HERO``) and ``[Hero]`` (a further character, written to ``character_presets``).
* ``HERO_KEYS``: a ``[Hero]`` block, with its own starting items (``inventory``, ``weapon``,
  ``offhand``, ``armor``) and the ``on_hp_change`` / ``on_status_change`` hooks.
* ``KIT_KEYS``: the ``[Kit]`` block, the protagonist's starting items. Its targets address the
  manifest root. The former ``extra: tag -> ITEMS`` key is an error: every hero has its own
  items now.
* ``HERO_WORLD_KEYS``: ``[World]`` keys of ``character_selection``.
"""

from __future__ import annotations

from backend.engine.blueprint.converters import (
    STAT_ALIASES,
    boolean,
    choice,
    ident,
    ident_list,
    integer,
    text,
)
from backend.engine.blueprint.field_spec_base import FieldSpec
from backend.engine.blueprint.hero_converters import (
    attribute_range,
    hero_tags,
    removed_kit_extra,
    stat_range,
)

HERO_PROFILE_KEYS: dict[str, FieldSpec] = {
    "role": FieldSpec("role"),
    "goal": FieldSpec("goal"),
    "character": FieldSpec("character"),
    "appearance": FieldSpec("appearance"),
    "teaser": FieldSpec("teaser"),
    "tags": FieldSpec("tags", hero_tags),
    "hp": FieldSpec("hp", integer),
    "mana": FieldSpec("mana", integer),
    "stamina": FieldSpec("stamina", integer),
    **{alias: FieldSpec(stat, integer) for alias, stat in STAT_ALIASES.items()},
}

# A hero's starting items; ``[Protagonist]`` has the same keys (``field_specs``).
HERO_ITEM_KEYS: dict[str, FieldSpec] = {
    "inventory": FieldSpec("starting_inventory", ident_list, "refs"),
    "weapon": FieldSpec("starting_equipment.MainHand", ident, "ref"),
    "offhand": FieldSpec("starting_equipment.OffHand", ident, "ref"),
    "armor": FieldSpec("starting_equipment.Chest", ident, "ref"),
}
HERO_HOOK_KEYS: dict[str, FieldSpec] = {
    key: spec
    for hook in ("on_hp_change", "on_status_change")
    for key, spec in (
        (hook, FieldSpec(f"{hook}_script", text, "script")),
        (f"{hook}_text", FieldSpec(f"{hook}_text")),
    )
}

HERO_KEYS: dict[str, FieldSpec] = {
    **HERO_PROFILE_KEYS,
    **HERO_ITEM_KEYS,
    **HERO_HOOK_KEYS,
    "description": FieldSpec("description"),
    "voice": FieldSpec("voice"),
}

KIT_KEYS: dict[str, FieldSpec] = {
    "inventory": FieldSpec("protagonist.starting_inventory", ident_list, "refs"),
    "weapon": FieldSpec("protagonist.starting_equipment.MainHand", ident, "ref"),
    "offhand": FieldSpec("protagonist.starting_equipment.OffHand", ident, "ref"),
    "armor": FieldSpec("protagonist.starting_equipment.Chest", ident, "ref"),
    "extra": FieldSpec("starting_kit_extras", removed_kit_extra, "kit", repeat=True),
}

HERO_WORLD_KEYS: dict[str, FieldSpec] = {
    "hero_selection": FieldSpec(
        "character_selection.mode",
        choice("fixed", "choose", aliases={"choice": "choose", "select": "choose"}),
    ),
    "default_hero": FieldSpec("character_selection.default_hero_id", ident),
    "hero_tags": FieldSpec("character_selection.known_tags", hero_tags),
    "hero_sources": FieldSpec(
        "character_selection.hero_sources",
        choice(
            "adventure",
            "library",
            "both",
            aliases={"prepared": "adventure", "own": "library", "players": "library"},
        ),
    ),
    "library_heroes": FieldSpec("character_selection.allow_library", boolean),
    "portrait_redraw": FieldSpec("character_selection.allow_portrait_redraw", boolean),
    "hero_attributes": FieldSpec("character_selection.stat_rules.attributes", attribute_range),
    "hero_budget": FieldSpec("character_selection.stat_rules.attribute_budget", integer),
    "hero_hp": FieldSpec("character_selection.stat_rules.hp", stat_range),
    "hero_stamina": FieldSpec("character_selection.stat_rules.stamina", stat_range),
    "hero_mana": FieldSpec("character_selection.stat_rules.mana", stat_range),
}
