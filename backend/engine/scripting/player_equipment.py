"""Read-only equipment inspection on ``tw.player``.

Values come from the avatar data filled by ``engine.characters.hero_profile.script_avatar_data``.
"""

from __future__ import annotations

from typing import Any


def _entry_dict(raw: Any) -> dict[str, Any] | None:
    if isinstance(raw, dict) and raw:
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        token = raw.strip()
        return {"id": token, "name": token}
    return None


def _slot_key(raw: str) -> str:
    return str(raw or "").strip().lower().replace(" ", "").replace("_", "")


class PlayerEquipmentMixin:
    """Mixed into ``PlayerProxy``; needs ``self._avatar``."""

    _avatar: dict[str, Any]

    @property
    def equipment(self) -> dict[str, dict[str, Any]]:
        """Occupied equipment slots as ``{slot: item_dict}``."""
        raw_eq = self._avatar.get("equipment")
        if not isinstance(raw_eq, dict):
            return {}
        result: dict[str, dict[str, Any]] = {}
        for slot, raw_item in raw_eq.items():
            entry = _entry_dict(raw_item)
            if entry is not None:
                result[str(slot)] = entry
        return result

    @property
    def equipped_ids(self) -> list[str]:
        """IDs of all currently equipped items."""
        return [str(entry["id"]) for entry in self.equipment.values() if entry.get("id")]

    def equipped(self, slot: str) -> dict[str, Any] | None:
        """Returns a copy of the item equipped in ``slot`` (case-insensitive), or ``None``."""
        wanted = _slot_key(slot)
        if not wanted:
            return None
        for key, entry in self.equipment.items():
            if _slot_key(key) == wanted:
                return dict(entry)
        return None

    def equipped_slot(self, item_id_or_name: str) -> str | None:
        """Returns the slot holding an item by ID or name (case-insensitive), or ``None``."""
        wanted = str(item_id_or_name or "").strip().lower()
        if not wanted:
            return None
        for slot, entry in self.equipment.items():
            item_id = str(entry.get("id") or "").strip().lower()
            item_name = str(entry.get("name") or "").strip().lower()
            if wanted in (item_id, item_name):
                return slot
        return None

    def has_equipped(self, item_id_or_name: str) -> bool:
        """True when an item matching this ID or name (case-insensitive) is equipped."""
        return self.equipped_slot(item_id_or_name) is not None
