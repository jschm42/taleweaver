"""World generation schema for the adventure's characters (spec ``docs/specs/selectable_protagonists.md``).

The generated ``protagonist`` becomes character ``HERO``; ``character_presets`` add further
heroes, each with its own starting items, special actions and triggers (a hero that names no
items gets a copy of the protagonist's). The manifest applier turns them into the adventure's
characters (``manifest_apply/roster_apply.py``); their items start in the player's inventory
slot and the session start hands the chosen hero's items out.

``EquipmentSchema`` and ``SpecialActionSchema`` live in ``world_schemas``, which imports this
module; ``world_schemas`` resolves them with ``HeroPresetSchema.model_rebuild``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, Optional

from pydantic import Field

from backend.engine.world.combat_profile_schemas import TalentSchema
from backend.engine.world.schema_base import WorldBaseSchema

if TYPE_CHECKING:
    from backend.engine.world.world_schemas import EquipmentSchema, SpecialActionSchema


class HeroPresetSchema(WorldBaseSchema):
    id: str = Field(
        ...,
        description="Upper-case slug of the hero, e.g. 'THIEF'. Never 'HERO' or 'GHOST' (reserved).",
    )
    name: str = Field(..., description="The hero's name.")
    role: str = Field(..., description="Class or narrative role, e.g. 'Cat burglar'.")
    teaser: str = Field(
        default="", description="One line for the selection card, max 160 characters."
    )
    description: str = Field(..., description="Appearance and backstory.")
    goal: str = Field(default="", description="Primary motivation, max 200 characters.")
    character: str = Field(default="", description="Personality and quirks, max 200 characters.")
    appearance: str = Field(
        default="",
        description="Comma-separated English visual keywords for the portrait, max 100 characters.",
    )
    tags: list[str] = Field(
        default=[],
        description=(
            "Lower-case tags the adventure reacts to (e.g. 'thief', 'mage'); scripts read them "
            "with tw.player.has_tag(tag)."
        ),
    )
    strength: int = Field(10, description="Strength (1-99)")
    dexterity: int = Field(10, description="Dexterity (1-99)")
    intelligence: int = Field(10, description="Intelligence (1-99)")
    wisdom: int = Field(10, description="Wisdom (1-99)")
    charisma: int = Field(10, description="Charisma (1-99)")
    armor_class: int = Field(10, description="Armor class (1-99)")
    hp: int = Field(100, description="Health points (60-120)")
    stamina: int = Field(80, description="Stamina (60-100)")
    mana: int = Field(0, description="Mana (0-300)")
    voice: Optional[str] = Field(
        None, description="Optional voice, same format as the protagonist's."
    )
    talents: list[TalentSchema] = Field(
        default=[], description="Up to 4 non-combat talents of this hero. Use [] for none."
    )
    starting_inventory: list[str] = Field(
        default=[],
        description=(
            "Ids of existing `objects` this hero starts with. Use [] to give the hero the "
            "protagonist's starting items."
        ),
    )
    starting_equipment: Optional[EquipmentSchema] = Field(
        default=None,
        description="This hero's equipped items (ids of `objects`); null for the protagonist's.",
    )
    special_actions: list[SpecialActionSchema] = Field(
        default=[], description="Up to 5 special combat actions of this hero. Use [] for none."
    )
    on_hp_change_script: str = Field(
        default="", description="Optional script run when this hero's HP change. '' for none."
    )
    on_hp_change_text: str = Field(
        default="", description="Optional text shown when this hero's HP change. '' for none."
    )
    on_status_change_script: str = Field(
        default="",
        description="Optional script run when this hero's status or stats change. '' for none.",
    )
    on_status_change_text: str = Field(
        default="",
        description="Optional text shown when this hero's status or stats change. '' for none.",
    )

    model_config = {"extra": "forbid"}


class HeroSelectionSchema(WorldBaseSchema):
    mode: Literal["fixed", "choose"] = Field(
        "choose",
        description="'choose' shows the hero selection at session start; 'fixed' plays the preselected hero.",
    )
    default_hero_id: str = Field(
        default="HERO",
        description="Hero preselected on the selection screen: 'HERO' (the protagonist) or a preset id.",
    )
    known_tags: list[str] = Field(
        default=[], description="All hero tags the adventure's scripts react to."
    )

    model_config = {"extra": "forbid"}
