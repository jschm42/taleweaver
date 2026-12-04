"""World generation schema for selectable heroes (spec ``docs/specs/selectable_protagonists.md``).

The generated ``protagonist`` stays the default hero and its starting items the default kit.
These optional parts add further heroes (``character_presets``), the selection settings and
items for heroes with a tag (``starting_kit_extras``). The manifest applier reads them through
``engine/characters/transfer.py``; kit-extra items start in the player's inventory slot
(``manifest_apply/apply.py``) and the session start hands them out by tag.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import Field

from backend.engine.world.combat_profile_schemas import TalentSchema
from backend.engine.world.schema_base import WorldBaseSchema


class HeroPresetSchema(WorldBaseSchema):
    id: str = Field(
        ..., description="Upper-case slug of the hero, e.g. 'THIEF'. Never 'HERO' (reserved)."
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
            "Lower-case tags the adventure reacts to (e.g. 'thief', 'mage'); they pick the "
            "starting-kit extras and scripts read them with tw.player.has_tag(tag)."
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

    model_config = {"extra": "forbid"}


class HeroSelectionSchema(WorldBaseSchema):
    mode: Literal["fixed", "choose"] = Field(
        "choose",
        description="'choose' shows the hero selection at session start; 'fixed' plays the default hero.",
    )
    default_hero_id: str = Field(
        default="HERO",
        description="Hero preselected on the selection screen: 'HERO' (the protagonist) or a preset id.",
    )
    known_tags: list[str] = Field(
        default=[], description="All hero tags the adventure reacts to (kit extras, scripts)."
    )
    default_tags: list[str] = Field(
        default=[], description="Tags of the protagonist (default hero)."
    )
    default_teaser: str = Field(
        default="", description="Selection-card line for the protagonist, max 160 characters."
    )

    model_config = {"extra": "forbid"}


class KitExtraSchema(WorldBaseSchema):
    tag: str = Field(..., description="Hero tag that receives these items, e.g. 'thief'.")
    inventory: list[str] = Field(
        default=[], description="Ids of existing `objects` this hero starts with."
    )

    model_config = {"extra": "forbid"}
