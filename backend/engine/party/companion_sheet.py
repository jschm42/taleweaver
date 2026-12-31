"""The companion's page of the hero dialog: ``sheet["companion"]``.

The hero dialog switches between the protagonist and the active companion. This builds the
companion's half: portrait, vitals, attributes (with equipment bonuses), party settings, the
items it carries (hydrated from the item rows, like the protagonist's inventory; equipped items
are listed under ``equipment`` instead) and its abilities with the player's on/off switches.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.combat.npc_attack import NPC_ATTRIBUTE_KEYS, armor_class_value
from backend.engine.combat.special_attacks import normalize_special_actions
from backend.engine.party.companion_config import TACTICS, companion_config
from backend.engine.party.equipment import (
    EQUIPMENT_SLOTS,
    can_wear_equipment,
    carried_equipment,
    equipment_modifiers,
)
from backend.engine.party.follow import companion_scene_id, is_out_of_action, session_npc
from backend.engine.party.held_items import held_entries, held_items
from backend.engine.party.party_state import read_party
from backend.engine.rules.item_payload import with_live_item_state
from backend.models.session_state import SessionState
from backend.models.world_entity import WorldEntity


def _vitals(entity_states: dict[str, Any], row: WorldEntity) -> dict[str, Any]:
    entry = entity_states.get(row.id) if isinstance(entity_states.get(row.id), dict) else {}
    vitals = {}
    for key in ("hp", "max_hp", "mana", "max_mana", "stamina", "max_stamina"):
        value = entry.get(key, getattr(row, key, None))
        vitals[key] = value if isinstance(value, int) else None
    return vitals


def _attributes(row: WorldEntity, modifiers: dict[str, int]) -> dict[str, Any]:
    """Attributes and armor class including the bonuses of the equipped items."""
    stats = {}
    for key in NPC_ATTRIBUTE_KEYS:
        base = getattr(row, f"stat_modifier_{key}", None)
        stats[key] = (base if isinstance(base, int) else 10) + modifiers.get(key, 0)
    stats["armor_class"] = armor_class_value(row.stat_modifier_armor_class) + modifiers.get(
        "armor_class", 0
    )
    return stats


def _abilities(row: WorldEntity, party: Any) -> list[dict[str, Any]]:
    """The NPC's special actions (editor) with the player's on/off switch."""
    meta = row.metadata_json if isinstance(row.metadata_json, dict) else {}
    return [
        {
            "id": action["id"],
            "name": action["name"],
            "description": action["description"],
            "category": action["category"],
            "cost_type": action["cost_type"],
            "cost": action["cost"],
            "enabled": party.ability_enabled(row.id, action["id"]),
        }
        for action in normalize_special_actions(meta.get("special_actions"))
    ]


async def build_companion_sheet(
    db: AsyncSession, state: SessionState, image_map: dict[str, Any]
) -> Optional[dict[str, Any]]:
    """The active companion's sheet, or None without one."""
    party = read_party(state.entity_states)
    row = await session_npc(db, state.session_id, party.active_id) if party.active_id else None
    if row is None:
        return None
    states = dict(state.entity_states or {})
    config = companion_config(row.metadata_json if isinstance(row.metadata_json, dict) else {})
    default_tactics = config.tactics if config else TACTICS[0]
    items = [
        with_live_item_state(item, states)
        for item in await held_items(db, state.session_id, held_entries(states, row), image_map)
    ]
    by_id = {str(item.get("id", "")).upper(): item for item in items}
    can_equip = can_wear_equipment(row.npc_type)
    equipped = carried_equipment(states, row.id, set(by_id), row.npc_type)
    equipped_items = [by_id[item_id.upper()] for item_id in equipped.values()]
    equipped_ids = {item_id.upper() for item_id in equipped.values()}
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "npc_type": row.npc_type,
        "image_url": image_map.get(row.id) or row.image_url,
        **_vitals(states, row),
        "stats": _attributes(row, equipment_modifiers(equipped_items)),
        "inventory": [i for i in items if str(i.get("id", "")).upper() not in equipped_ids],
        # Animals and monsters have no slots: no Equipped tab, everything is inventory.
        "can_equip": can_equip,
        "equipment": {
            slot: by_id.get(equipped[slot].upper()) if slot in equipped else None
            for slot in EQUIPMENT_SLOTS
        }
        if can_equip
        else {},
        "abilities": _abilities(row, party),
        "present": companion_scene_id(states, row) == str(state.current_scene_id or ""),
        "following": party.following,
        "is_defeated": is_out_of_action(states, row),
        "tactics": party.tactics.get(row.id) or default_tactics,
        "banter": config.banter if config else "NORMAL",
    }
