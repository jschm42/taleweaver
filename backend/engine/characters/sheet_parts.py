"""AI generation of an adventure character in parts: profile, stats, starting items, combat.

The character form asks for any mix of parts. Profile and stats come from one
``CharacterDraftSchema`` call (``sheet_generator``); the starting items and the combat skills
each get a call of their own that sees the character (the form's sheet merged with what was
generated before) and, for items, the adventure's carriable items. Item ids the model invents
or puts into a slot they cannot go into are dropped (``items_to_sheet``). Nothing is stored.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.engine.characters.character import kit_equipment, kit_inventory
from backend.engine.characters.sheet import ATTRIBUTES, TEXT_LIMITS, VITALS
from backend.engine.combat.special_attacks import normalize_special_actions
from backend.engine.rules.talents import normalize_talents
from backend.engine.world.combat_profile_schemas import TalentSchema
from backend.engine.world.section_context import clip
from backend.engine.world.world_schemas import EquipmentSchema, SpecialActionSchema

Part = Literal["profile", "stats", "items", "combat"]
DEFAULT_PARTS: tuple[Part, ...] = ("profile", "stats")
PROFILE_KEYS = (*(key for key in TEXT_LIMITS if key != "voice"), "tags")
STATS_KEYS = (*ATTRIBUTES, *VITALS)
# Items a hero can carry; containers, switches, recipes and scenery stay in the world.
CARRIABLE_TYPES = {"WEAPON", "WEARABLE", "CONSUMABLE", "KEY", "READABLE"}
_HAND_SLOTS = {"MainHand", "OffHand"}
_MAX_CATALOG = 120
_MAX_SKILLS = 3


class CharacterItemsDraft(BaseModel):
    """The starting items the model picks from the adventure's item list."""

    starting_inventory: list[str] = Field(
        default=[], description="2-6 item IDS from the list, carried in the backpack."
    )
    starting_equipment: EquipmentSchema = Field(
        ..., description="Item IDS from the list worn in each slot; empty string for none."
    )

    model_config = {"extra": "forbid"}


class CharacterCombatDraft(BaseModel):
    """Combat actions and non-combat talents that fit the character."""

    special_actions: list[SpecialActionSchema] = Field(
        default=[], description="1-3 special combat actions (attacks, heals, tricks)."
    )
    talents: list[TalentSchema] = Field(
        default=[], description="0-3 non-combat talents the player can use while exploring."
    )

    model_config = {"extra": "forbid"}


ITEMS_SYSTEM_PROMPT = (
    "You equip a player character of TaleWeaver, a text adventure engine, for the start of an "
    "adventure. Pick ONLY item ids from the AVAILABLE ITEMS list; never invent ids. Give the "
    "character what fits their role and story: a weapon or tool in the main hand if any fits, "
    "worn gear in matching slots (only WEARABLE items in Head/Neck/Chest/Arms/Hands/Legs/Feet/"
    "rings; WEAPON or WEARABLE items in MainHand/OffHand) and 2-6 useful items in the backpack. "
    "Never pick items marked as quest items. Leave slots empty rather than forcing a bad fit."
)

COMBAT_SYSTEM_PROMPT = (
    "You design the abilities of a player character of TaleWeaver, a text adventure engine. "
    "Give 1-3 special combat actions and 0-3 non-combat talents that fit the character's role, "
    "attributes and story. Balance costs against their resources (mana 0 means stamina "
    "costs only). Ids are UPPER_SNAKE_CASE. Write names, descriptions and hints in {language}."
)


def wanted_parts(raw: Iterable[str], allowed: Iterable[str]) -> list[Part]:
    """The requested parts the caller supports, in a fixed order; default profile and stats."""
    allowed_set = set(allowed)
    requested = {part for part in raw if part in allowed_set}
    order: tuple[Part, ...] = ("profile", "stats", "items", "combat")
    return [part for part in order if part in requested] or list(DEFAULT_PARTS)


def pick_parts(sheet: dict[str, Any], parts: Iterable[str]) -> dict[str, Any]:
    """The profile and/or stats keys of a generated sheet."""
    keys: list[str] = []
    if "profile" in parts:
        keys += PROFILE_KEYS
    if "stats" in parts:
        keys += STATS_KEYS
    return {key: sheet[key] for key in keys if key in sheet}


def carriable_items(objects: Iterable[Any]) -> list[dict[str, Any]]:
    """``{id, name, type, slots, quest}`` of the template objects a hero can start with."""
    catalog = []
    for obj in objects:
        item_type = str(getattr(obj, "item_type", "") or "").upper()
        if item_type not in CARRIABLE_TYPES:
            continue
        meta = getattr(obj, "metadata_json", None) or {}
        catalog.append(
            {
                "id": obj.id,
                "name": getattr(obj, "name", "") or obj.id,
                "type": item_type,
                "slots": list(getattr(obj, "wearable_slots", None) or []),
                "quest": bool(meta.get("quest_item")) if isinstance(meta, dict) else False,
            }
        )
    return catalog[:_MAX_CATALOG]


def _catalog_line(item: dict[str, Any]) -> str:
    slots = f", slots {'/'.join(item['slots'])}" if item["slots"] else ""
    quest = ", QUEST ITEM" if item["quest"] else ""
    return f"- {item['id']}: {item['name']} ({item['type']}{slots}{quest})"


def character_summary(sheet: dict[str, Any]) -> str:
    """The character as the items and combat prompts see it."""
    stats = ", ".join(f"{key} {sheet.get(key)}" for key in (*VITALS, *ATTRIBUTES) if key in sheet)
    lines = [
        f"Name: {sheet.get('name') or 'unnamed'}",
        f"Role: {sheet.get('role') or ''}",
        f"Tags: {', '.join(sheet.get('tags') or [])}",
        f"Description: {clip(sheet.get('description') or '', 800)}",
        f"Stats: {stats}" if stats else "",
    ]
    return "\n".join(line for line in lines if line.split(": ", 1)[-1].strip())


def _with_wish(parts: list[str], description: str) -> str:
    wish = clip(description, 1000)
    if wish:
        parts.append(f"AUTHOR'S DESCRIPTION OF THE CHARACTER:\n{wish}")
    return "\n\n".join(parts)


def build_items_prompt(
    sheet: dict[str, Any], catalog: list[dict[str, Any]], description: str = ""
) -> str:
    items = "\n".join(_catalog_line(item) for item in catalog) or "(none)"
    return _with_wish(
        [f"CHARACTER:\n{character_summary(sheet)}", f"AVAILABLE ITEMS:\n{items}"], description
    )


def build_combat_prompt(sheet: dict[str, Any], setting: str = "", description: str = "") -> str:
    parts = [f"ADVENTURE SETTING:\n{setting}"] if setting else []
    parts.append(f"CHARACTER:\n{character_summary(sheet)}")
    return _with_wish(parts, description)


def combat_system_prompt(language: str | None) -> str:
    return COMBAT_SYSTEM_PROMPT.format(language=language or "English")


def _fits_slot(item: dict[str, Any], slot: str) -> bool:
    if slot in _HAND_SLOTS:
        return item["type"] in {"WEAPON", "WEARABLE"}
    return bool(item["type"] == "WEARABLE")


def items_to_sheet(draft: CharacterItemsDraft, catalog: list[dict[str, Any]]) -> dict[str, Any]:
    """Starting items with only known, non-quest ids, each item used once."""
    known = {item["id"]: item for item in catalog if not item["quest"]}
    equipment = {
        slot: item_id
        for slot, item_id in kit_equipment(draft.starting_equipment.model_dump()).items()
        if item_id in known and _fits_slot(known[item_id], slot)
    }
    worn = set(equipment.values())
    inventory = [
        item_id
        for item_id in kit_inventory(draft.starting_inventory)
        if item_id in known and item_id not in worn
    ]
    return {"starting_inventory": inventory, "starting_equipment": equipment}


def combat_to_sheet(draft: CharacterCombatDraft) -> dict[str, Any]:
    actions = [action.model_dump(exclude_none=True) for action in draft.special_actions]
    talents = [talent.model_dump(exclude_none=True) for talent in draft.talents]
    return {
        "special_actions": normalize_special_actions(actions)[:_MAX_SKILLS],
        "talents": normalize_talents(talents)[:_MAX_SKILLS],
    }
