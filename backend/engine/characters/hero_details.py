"""What the hero selection's detail view shows beyond the card front.

The card front carries name, role, tags, teaser and stats; the detail view adds the profile texts
(backstory is already on the card as ``description``), the talents, the special actions and the
starting items. Items are resolved against the adventure's world objects by the caller
(``hero_card_items.attach_hero_items``); here they are only listed as ``(item id, slot)``.
Spec: docs/specs/selectable_protagonists.md.
"""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.combat.special_attacks import normalize_special_actions


def _ability(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": str(raw.get("name") or raw.get("id") or ""),
        "description": str(raw.get("description") or ""),
        "cost": raw.get("cost") or 0,
        "cost_type": str(raw.get("cost_type") or ""),
        "max_uses": raw.get("max_uses"),
    }


def profile_details(sheet: dict[str, Any]) -> dict[str, Any]:
    """Profile texts, talents and special actions of a (normalized) sheet."""
    return {
        "goal": sheet.get("goal") or "",
        "personality": sheet.get("character") or "",
        "appearance": sheet.get("appearance") or "",
        "talents": [_ability(t) for t in sheet.get("talents") or [] if isinstance(t, dict)],
        "special_actions": [
            _ability(a) for a in normalize_special_actions(sheet.get("special_actions"))
        ],
    }


def kit_entries(inventory: list[str], equipment: dict[str, str]) -> list[tuple[str, Optional[str]]]:
    """``(item id, slot)``: worn items first, then the carried ones not worn."""
    entries: list[tuple[str, Optional[str]]] = list(
        (item_id, slot) for slot, item_id in equipment.items()
    )
    worn = set(equipment.values())
    entries += [(item_id, None) for item_id in inventory if item_id not in worn]
    return entries


def item_views(entries: list[tuple[str, Optional[str]]], objects: dict[str, Any]) -> list[dict]:
    """Display data of the starting items; ids the adventure lacks are left out."""
    views = []
    for item_id, slot in entries:
        entity = objects.get(item_id)
        if entity is None:
            continue
        views.append(
            {
                "id": item_id,
                "name": entity.name,
                "description": entity.description or "",
                "image_url": entity.image_url,
                "item_type": entity.item_type,
                "slot": slot,
            }
        )
    return views
