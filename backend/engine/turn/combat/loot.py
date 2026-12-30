"""Loot normalization and the post-combat loot phase."""

from __future__ import annotations

import logging
import uuid
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from backend.models.session_state import SessionState
from backend.models.world_entity import WorldEntity

logger = logging.getLogger(__name__)

LOOT_HELP = (
    "Loot commands: /loot take <item>, /loot leave <item>, "
    "/loot take_all (everything into the inventory, ends the loot phase), "
    "/loot done (drops what is left into the scene)"
)
# Loot commands that end the loot phase (and trigger the aftermath narration).
LOOT_FINISH_ACTIONS = ("done", "take_all")


def drop_combat_state(state: SessionState) -> bool:
    """Removes the fight from the session state. Returns True when there was one."""
    states = dict(state.entity_states or {})
    # `combat_json` is a runtime mirror set by the turn manager, not a column.
    had_combat = getattr(state, "combat_json", None) is not None or "__combat__" in states
    state.combat_json = None
    if "__combat__" in states:
        states.pop("__combat__")
        state.entity_states = states
        flag_modified(state, "entity_states")
    return had_combat


def _find_loot_index(loot_items: list[dict[str, Any]], ref: str) -> int:
    low = ref.lower()
    for idx, item in enumerate(loot_items):
        if str(item.get("id", "")).lower() == low or str(item.get("name", "")).lower() == low:
            return idx
    return -1


class CombatLootMixin:
    """Loot normalization, scene drops and /loot commands."""

    async def _spawn_scene_item(self, item: dict[str, Any]) -> None:
        name = str(item.get("name") or "").strip()
        raw_id = str(item.get("id") or item.get("entity_id") or "").strip()

        ent_res = await self.db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == self.game_id, WorldEntity.entity_type == "OBJECT"
            )
        )
        all_objs = ent_res.scalars().all()

        existing_ent: Optional[WorldEntity] = None
        if raw_id:
            existing_ent = next(
                (o for o in all_objs if (o.id or "").strip().upper() == raw_id.upper()), None
            )
        if not existing_ent and name:
            existing_ent = next(
                (o for o in all_objs if (o.name or "").strip().lower() == name.lower()), None
            )

        if not existing_ent:
            logger.warning(
                "[Turn %s] Skipped spawning non-existent entity: ID=%s, Name=%s (dynamic item generation is disabled)",
                self.game_id,
                raw_id,
                name,
            )
            return

        # If a defeat script already moved this item into the player's inventory, do not duplicate it on the floor.
        states = dict(getattr(self.state, "entity_states", None) or {})
        ent_override = states.get(existing_ent.id) if isinstance(states, dict) else None
        carried_in_state = (
            bool(ent_override.get("is_in_inventory", existing_ent.is_in_inventory))
            if isinstance(ent_override, dict)
            else bool(existing_ent.is_in_inventory)
        )
        carried_on_avatar = any(
            isinstance(inv, dict) and str(inv.get("id") or "").upper() == existing_ent.id.upper()
            for inv in (getattr(self.avatar, "inventory", None) or [])
        )
        if carried_in_state or carried_on_avatar:
            return

        existing_ent.current_scene_id = self.state.current_scene_id
        existing_ent.is_in_inventory = False
        existing_ent.is_hidden = False
        self._update_entity_state(
            existing_ent.id,
            is_in_inventory=False,
            current_scene_id=self.state.current_scene_id,
            is_hidden=False,
        )

    async def _session_entity_id_exists(self, entity_id: str) -> bool:
        res = await self.db.execute(
            select(WorldEntity.pk)
            .where(WorldEntity.session_id == self.game_id, WorldEntity.id == entity_id)
            .limit(1)
        )
        return res.first() is not None

    async def _collect_existing_item_ids(self) -> set[str]:
        existing_ids: set[str] = {
            str(item.get("id"))
            for item in (self.avatar.inventory or [])
            if isinstance(item, dict) and item.get("id")
        }
        res = await self.db.execute(
            select(WorldEntity.id).where(WorldEntity.session_id == self.game_id)
        )
        existing_ids.update({row.id for row in res.all() if row.id})
        return existing_ids

    async def _resolve_loot_reference(self, ent_id: str) -> dict[str, Any]:
        ent = await self._load_session_entity(ent_id)
        if not ent and self.state and self.state.template_id:
            ent_res = await self.db.execute(
                select(WorldEntity).where(
                    (WorldEntity.template_id == self.state.template_id) & (WorldEntity.id == ent_id)
                )
            )
            ent = ent_res.scalars().first()
        if not ent:
            return {"id": ent_id, "name": ent_id}
        return {
            "id": ent.id,
            "name": ent.name,
            "description": ent.description,
            "image_url": ent.image_url,
            "item_type": ent.item_type,
            "wearable_slots": ent.wearable_slots,
            **(ent.metadata_json or {}),
        }

    async def _normalize_loot_items(self, items: list[Any]) -> list[dict[str, Any]]:
        """Normalizes loot (dicts or entity id strings) into dicts with ``id`` and ``name``."""
        normalized: list[dict[str, Any]] = []
        for it in items or []:
            if isinstance(it, dict):
                entry = dict(it)
                if not entry.get("id") and entry.get("name"):
                    entry["id"] = f"LOOT_{uuid.uuid4().hex[:8]}"
                normalized.append(entry)
            elif isinstance(it, str) and it.strip():
                normalized.append(await self._resolve_loot_reference(it.strip()))
        return normalized

    def _loot_take(self, combat: dict[str, Any], arg: str) -> str:
        loot_items = list(combat.get("loot_items") or [])
        idx = _find_loot_index(loot_items, arg)
        if idx < 0:
            return "Item not found in loot."
        picked = loot_items.pop(idx)
        self.avatar.inventory = [*list(self.avatar.inventory or []), picked]
        combat["loot_items"] = loot_items
        self._append_combat_log(combat, f"Loot taken: {picked.get('name', 'Unknown Item')}", "loot")
        self._set_combat_state(combat)
        return f"Added {picked.get('name', 'item')} to your inventory."

    async def _loot_leave(self, combat: dict[str, Any], arg: str) -> str:
        loot_items = list(combat.get("loot_items") or [])
        idx = _find_loot_index(loot_items, arg)
        if idx < 0:
            return "Item not found in loot."
        dropped = loot_items.pop(idx)
        await self._spawn_scene_item(dropped)
        combat["loot_items"] = loot_items
        self._append_combat_log(
            combat, f"Loot dropped to scene: {dropped.get('name', 'Unknown Item')}", "loot"
        )
        self._set_combat_state(combat)
        return f"{dropped.get('name', 'Item')} dropped to the current scene."

    async def _clear_combat_state(self) -> None:
        drop_combat_state(self.state)
        last_msg = await self._load_last_assistant_message()
        await self._generate_prompt_suggestions(last_msg)
        await self.db.commit()

    async def _loot_done(self, combat: dict[str, Any]) -> str:
        dropped_items = list(combat.get("loot_items") or [])
        for item in dropped_items:
            await self._spawn_scene_item(item)
        combat["loot_items"] = []
        combat["loot_pending"] = False
        combat.pop("outcome", None)
        combat["status_note"] = "Combat resolved."
        self._append_combat_log(combat, combat["status_note"], "loot")

        if combat.get("active"):
            self._set_combat_state(combat)
        else:
            await self._clear_combat_state()

        if not dropped_items:
            return "Combat finished. No loot remained to drop."
        names = [
            str(item.get("name") or item.get("id") or "Unknown Item") for item in dropped_items
        ]
        return "Loot dropped to the scene:\n" + "\n".join(f"- {name}" for name in names)

    async def settle_loot_on_scene_exit(self) -> str | None:
        """Close a finished fight's open loot phase when the player walks out of its scene.

        Remaining loot is dropped into the fight scene (still the current scene here), so a
        loot phase can never follow the player and block every later message.
        """
        combat = self._read_combat_state()
        if not combat or combat.get("active"):
            return None
        if not (combat.get("loot_pending") or combat.get("outcome")):
            return None
        dropped = list(combat.get("loot_items") or [])
        for item in dropped:
            await self._spawn_scene_item(item)
        drop_combat_state(self.state)
        if not dropped:
            return None
        names = [str(item.get("name") or item.get("id") or "Unknown Item") for item in dropped]
        return "You leave the remaining loot behind: " + ", ".join(names)

    async def _loot_take_all(self, combat: dict[str, Any]) -> str:
        """Moves every remaining loot item into the inventory and ends the loot phase."""
        taken = list(combat.get("loot_items") or [])
        names = [str(item.get("name") or item.get("id") or "Unknown Item") for item in taken]
        if taken:
            self.avatar.inventory = [*list(self.avatar.inventory or []), *taken]
            combat["loot_items"] = []
            self._append_combat_log(combat, f"Loot taken: {', '.join(names)}", "loot")
        await self._loot_done(combat)
        if not taken:
            return "Combat finished. No loot remained to take."
        return "Added to your inventory:\n" + "\n".join(f"- {name}" for name in names)

    async def _resolve_loot_command(self, user_msg: str, combat: dict[str, Any]) -> str | None:
        if not user_msg.lower().strip().startswith("/loot"):
            return None

        parts = user_msg.split(" ", 2)
        action = parts[1].lower() if len(parts) > 1 else ""
        arg = parts[2].strip() if len(parts) > 2 else ""

        finishers = {"done": self._loot_done, "take_all": self._loot_take_all}
        if action in finishers:
            return await finishers[action](combat)
        if action not in {"take", "leave", "drop"}:
            return LOOT_HELP
        if not arg:
            verb = "take" if action == "take" else "leave"
            return f"Usage: /loot {verb} <item id or item name>"
        if action == "take":
            return self._loot_take(combat, arg)
        return await self._loot_leave(combat, arg)
