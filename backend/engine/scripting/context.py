"""
Script execution context and transactional proxy models for TaleWeaver.

Encapsulates all runtime state reading and isolates all mutations
within a declarative ScriptChangeset.
"""

from __future__ import annotations

import hashlib
import logging
import random
import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from backend.engine.cutscenes.proxy import CutsceneProxy
from backend.engine.rules.exit_access import ACCESS_MODES
from backend.engine.rules.scene_image_variants import VARIANT_MODES
from backend.engine.scripting.audio_proxy import AudioProxy
from backend.engine.scripting.check_proxy import ChecksProxy
from backend.engine.scripting.dialog import DialogProxy
from backend.engine.scripting.gm_directions import clean_direction, queue_direction
from backend.engine.scripting.image_proxy import ImageGenerator, ImageProxy
from backend.engine.scripting.item_ops import ItemMover
from backend.engine.scripting.item_proxies import ItemHolderMixin, ItemManagerMixin, ItemOpsMixin
from backend.engine.scripting.item_resource_proxy import (
    ItemResourceManagerMixin,
    ItemResourceMixin,
)
from backend.engine.scripting.item_stack_proxy import (
    ItemStackManagerMixin,
    ItemStackMixin,
    PlayerStackMixin,
)
from backend.engine.scripting.item_tags_proxy import ItemTagLookupMixin, ItemTagsMixin
from backend.engine.scripting.item_transfer import inventory_entry, take_from_inventory
from backend.engine.scripting.llm_proxy import JsonProxy, LlmAsker, LlmProxy
from backend.engine.scripting.npc_attitude_proxy import NPCAttitudeManagerMixin, NPCAttitudeMixin
from backend.engine.scripting.npc_clone import NPCCloneManagerMixin, NPCCloneMixin
from backend.engine.scripting.npc_combat_group import (
    NPCCombatGroupManagerMixin,
    NPCCombatGroupMixin,
)
from backend.engine.scripting.npc_conversation_proxy import NPCConversationManagerMixin
from backend.engine.scripting.npc_directions import NPCDirectionManagerMixin, NPCDirectionMixin
from backend.engine.scripting.npc_memory_proxy import NPCMemoryManagerMixin, NPCMemoryMixin
from backend.engine.scripting.npc_persona import NPCPersonaManagerMixin, NPCPersonaMixin
from backend.engine.scripting.npc_routine_proxy import NPCRoutineManagerMixin, NPCRoutineMixin
from backend.engine.scripting.npc_spawn import NPCSpawnManagerMixin, NPCSpawnMixin
from backend.engine.scripting.npc_visibility import NPCVisibilityManagerMixin, NPCVisibilityMixin
from backend.engine.scripting.npc_vitals import NPCVitalsManagerMixin, NPCVitalsMixin
from backend.engine.scripting.party_proxy import PartyProxy
from backend.engine.scripting.player_equipment import PlayerEquipmentMixin
from backend.engine.scripting.player_inventory import InventoryProxy, PlayerInventoryMixin
from backend.engine.scripting.player_profile import PlayerProfileMixin
from backend.engine.scripting.status_proxies import NPCStatusMixin, PlayerStatusMixin
from backend.engine.scripting.switch_proxy import SwitchesProxy, SwitchProxy
from backend.engine.scripting.time_proxy import TimeProxy, default_clock_view
from backend.engine.scripting.travel_proxy import FastTravelMixin
from backend.engine.sessions.active_sequence import CLEARED_VAR

logger = logging.getLogger(__name__)


class ScriptMessage(str):
    """Subclass of str with an attached role ('assistant' or 'system').

    ``raw`` marks text the client shows verbatim, without dialogue or voice-tag parsing.
    """

    role: str = "system"
    raw: bool = False

    def __new__(cls, content: str, role: str = "system", raw: bool = False):
        obj = super().__new__(cls, content)
        obj.role = role
        obj.raw = raw
        return obj


class _TrackingList(list):
    """List subclass that mirrors appended messages into the parent changeset's ordered_messages."""

    def __init__(self, role: str, raw: bool, parent: Any):
        super().__init__()
        self._role = role
        self._raw = raw
        self._parent = parent

    def append(self, item: Any) -> None:
        super().append(item)
        parent = self._parent
        if parent is not None and hasattr(parent, "ordered_messages"):
            raw = bool(getattr(item, "raw", self._raw))
            role = str(getattr(item, "role", self._role))
            parent.ordered_messages.append(ScriptMessage(item, role=role, raw=raw))

    def extend(self, iterable: Any) -> None:
        for item in iterable:
            self.append(item)


MAX_SAVES_PER_SCRIPT = 3


@dataclass
class ScriptChangeset:
    """Collected mutations produced during script execution."""

    player_hp_change: int = 0
    player_mana_change: int = 0
    player_stamina_change: int = 0
    player_xp_change: int = 0
    player_new_items: list[dict[str, Any]] = field(default_factory=list)
    player_removed_item_ids: list[str] = field(default_factory=list)
    player_status_effects_add: list[str] = field(default_factory=list)
    player_status_effects_remove: list[str] = field(default_factory=list)
    player_status_effect_ops: list[dict[str, Any]] = field(default_factory=list)
    pending_status_hooks: list[dict[str, Any]] = field(default_factory=list)

    teleport_scene_id: Optional[str] = None
    teleport_dynamic_request: Optional[dict[str, Any]] = None
    entity_movements: list[dict[str, Any]] = field(default_factory=list)
    entity_updates: list[dict[str, Any]] = field(default_factory=list)
    exit_updates: list[dict[str, Any]] = field(default_factory=list)
    npc_attack_requests: list[str] = field(default_factory=list)

    narrative_messages: list[str] = field(default_factory=list)
    system_messages: list[str] = field(default_factory=list)
    ordered_messages: list[ScriptMessage] = field(default_factory=list)
    gm_directions: list[str] = field(default_factory=list)
    # Init-script callbacks {handler, args} to run once the next narration is done.
    after_narration: list[dict[str, Any]] = field(default_factory=list)
    rejected_actions: list[str] = field(default_factory=list)
    new_memories: list[dict[str, Any]] = field(default_factory=list)

    completed_quest_ids: list[str] = field(default_factory=list)
    failed_quest_ids: list[str] = field(default_factory=list)
    granted_award_keys: list[str] = field(default_factory=list)
    sequence_completed: bool = False
    sequence_start_id: Optional[str] = None
    sequence_end_id: Optional[str] = None
    sequence_advance: bool = True
    # tw.sequences.clear(): no active sequence, without completing the current one.
    sequence_cleared: bool = False
    completed_sequence_ids: list[str] = field(default_factory=list)

    var_updates: dict[str, Any] = field(default_factory=dict)
    story_flag_updates: dict[str, Any] = field(default_factory=dict)
    game_completed: bool = False
    game_over: bool = False
    status_note: Optional[str] = None
    completed_condition_override: Optional[str] = None
    gameover_condition_override: Optional[str] = None
    completed_guard_expression_override: Optional[str] = None
    gameover_guard_expression_override: Optional[str] = None
    pending_dialog: Optional[dict[str, Any]] = None
    cloned_entities: list[dict[str, Any]] = field(default_factory=list)
    save_requests: list[str] = field(default_factory=list)
    # Ordered tw.time operations, replayed by game_clock.apply_clock_ops.
    clock_ops: list[dict[str, Any]] = field(default_factory=list)
    # tw.story.skip_narration(): the next Pass 2 produces no narration (narration_skip.py).
    skip_narration: bool = False
    # Ordered tw.audio operations, replayed by audio_state.apply_audio_ops.
    audio_ops: list[dict[str, Any]] = field(default_factory=list)
    # Ordered tw.party operations, replayed by party_ops.apply_party_ops.
    party_ops: list[dict[str, Any]] = field(default_factory=list)
    # tw.game.set_respawn_point: new revival point ("" = back to the start scene).
    respawn_point: Optional[str] = None
    # Ordered tw.npcs memory operations, replayed by npc_memory.apply_npc_memory_ops.
    npc_memory_ops: list[dict[str, Any]] = field(default_factory=list)
    # tw.npcs attitude changes, replayed by attitudes.core.apply_attitude_ops.
    attitude_ops: list[dict[str, Any]] = field(default_factory=list)
    # Ordered tw.npcs conversation operations, replayed by conversations.ops.
    conversation_ops: list[dict[str, Any]] = field(default_factory=list)
    # Ordered npc.routine operations, replayed by npc_routines.apply_routine_ops.
    routine_ops: list[dict[str, Any]] = field(default_factory=list)
    # Ordered spawn/despawn/respawn operations, replayed by npc_pool.apply_npc_pool_ops.
    npc_pool_ops: list[dict[str, Any]] = field(default_factory=list)
    # Ordered tw.exits.set_access operations, replayed by exit_access.apply_exit_access_ops.
    exit_access_ops: list[dict[str, Any]] = field(default_factory=list)
    # Ordered tw.scene.set_image_variant operations, replayed by apply_scene_image_ops.
    scene_image_ops: list[dict[str, Any]] = field(default_factory=list)
    # Ordered tw.game fast travel operations, replayed by fast_travel.apply_travel_ops.
    travel_ops: list[dict[str, Any]] = field(default_factory=list)
    # tw.cutscene.play ids in call order, queued by cutscenes.queue.apply_cutscene_ops.
    cutscene_ops: list[str] = field(default_factory=list)
    # tw.checks operations, replayed by check_proxy.apply_check_ops.
    check_ops: list[dict[str, Any]] = field(default_factory=list)
    # Item IDs whose resource dropped from > 0 to 0 in this script run.
    depleted_item_ids: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not isinstance(self.narrative_messages, _TrackingList):
            initial_narrative = list(self.narrative_messages)
            tracking_narrative = _TrackingList("assistant", False, self)
            self.narrative_messages = tracking_narrative
            tracking_narrative.extend(initial_narrative)
        if not isinstance(self.system_messages, _TrackingList):
            initial_system = list(self.system_messages)
            tracking_system = _TrackingList("system", False, self)
            self.system_messages = tracking_system
            tracking_system.extend(initial_system)

    @property
    def has_changes(self) -> bool:
        """Returns True if any mutation or message is present in the changeset."""
        return bool(
            self.player_hp_change
            or self.player_mana_change
            or self.player_stamina_change
            or self.player_xp_change
            or self.player_new_items
            or self.player_removed_item_ids
            or self.player_status_effects_add
            or self.player_status_effects_remove
            or self.player_status_effect_ops
            or self.pending_status_hooks
            or self.teleport_scene_id
            or self.teleport_dynamic_request
            or self.entity_movements
            or self.entity_updates
            or self.exit_updates
            or self.npc_attack_requests
            or self.narrative_messages
            or self.system_messages
            or self.ordered_messages
            or self.save_requests
            or self.gm_directions
            or self.after_narration
            or self.rejected_actions
            or self.new_memories
            or self.completed_quest_ids
            or self.failed_quest_ids
            or self.granted_award_keys
            or self.sequence_completed
            or self.sequence_start_id is not None
            or self.sequence_end_id is not None
            or self.sequence_cleared
            or self.var_updates
            or self.story_flag_updates
            or self.game_completed
            or self.game_over
            or self.completed_condition_override
            or self.gameover_condition_override
            or self.completed_guard_expression_override
            or self.gameover_guard_expression_override
            or self.pending_dialog
            or self.cloned_entities
            or self.clock_ops
            or self.audio_ops
            or self.party_ops
            or self.respawn_point is not None
            or self.npc_memory_ops
            or self.attitude_ops
            or self.conversation_ops
            or self.routine_ops
            or self.npc_pool_ops
            or self.exit_access_ops
            or self.scene_image_ops
            or self.travel_ops
            or self.skip_narration
            or self.cutscene_ops
            or self.check_ops
            or self.depleted_item_ids
        )


class PlayerProxy(
    PlayerInventoryMixin,
    PlayerStackMixin,
    PlayerEquipmentMixin,
    PlayerProfileMixin,
    PlayerStatusMixin,
):
    """Safe proxy for inspecting and mutating the player character."""

    def __init__(
        self,
        avatar_data: dict[str, Any],
        changeset: ScriptChangeset,
        *,
        status_catalog: Optional[dict[str, dict[str, Any]]] = None,
        elapsed_ticks: int = 0,
    ):
        self._avatar = avatar_data
        self._changeset = changeset
        self._status_catalog = status_catalog or {}
        self._elapsed_ticks = int(elapsed_ticks or 0)

    @property
    def hp(self) -> int:
        return int(self._avatar.get("hp", 100)) + self._changeset.player_hp_change

    @property
    def mana(self) -> int:
        return int(self._avatar.get("mana", 50)) + self._changeset.player_mana_change

    @property
    def stamina(self) -> int:
        return int(self._avatar.get("stamina", 100)) + self._changeset.player_stamina_change

    @property
    def xp(self) -> int:
        return int(self._avatar.get("xp", 0)) + self._changeset.player_xp_change

    @property
    def name(self) -> str:
        return str(self._avatar.get("name", "Protagonist"))

    def modify_hp(self, delta: int) -> None:
        self._changeset.player_hp_change += int(delta)

    def damage(self, amount: int) -> None:
        """Deals damage to the player."""
        self.modify_hp(-abs(int(amount)))

    def heal(self, amount: int) -> None:
        """Restores player HP."""
        self.modify_hp(abs(int(amount)))

    def get_stat(self, stat_name: str, default: Any = 0) -> Any:
        name_lower = str(stat_name).strip().lower()
        stat_map = {"hp": self.hp, "mana": self.mana, "stamina": self.stamina, "xp": self.xp}
        if name_lower in stat_map:
            return stat_map[name_lower]
        if f"__stat_{name_lower}" in self._changeset.var_updates:
            return self._changeset.var_updates[f"__stat_{name_lower}"]
        return self._avatar.get(
            name_lower, self._avatar.get(f"stat_modifier_{name_lower}", default)
        )

    def set_stat(self, stat_name: str, val: Any) -> None:
        name_lower = str(stat_name).strip().lower()
        if name_lower == "hp":
            self.modify_hp(int(val) - self.hp)
        elif name_lower == "mana":
            self.modify_mana(int(val) - self.mana)
        elif name_lower == "stamina":
            self.modify_stamina(int(val) - self.stamina)
        elif name_lower == "xp":
            self.modify_xp(int(val) - self.xp)
        else:
            self._changeset.var_updates[f"__stat_{name_lower}"] = val

    def _resource_cap(self, key: str, default_cap: int = 200) -> int:
        raw = self._avatar.get(f"max_{key}")
        return (
            int(raw)
            if isinstance(raw, int) and not isinstance(raw, bool) and raw > 0
            else default_cap
        )

    def modify_mana(self, delta: int) -> int:
        cap = self._resource_cap("mana")
        target = max(0, min(cap, self.mana + int(delta)))
        base = int(self._avatar.get("mana", 50))
        self._changeset.player_mana_change = target - base
        return target

    def modify_stamina(self, delta: int) -> int:
        cap = self._resource_cap("stamina")
        target = max(0, min(cap, self.stamina + int(delta)))
        base = int(self._avatar.get("stamina", 100))
        self._changeset.player_stamina_change = target - base
        return target

    def modify_xp(self, delta: int) -> None:
        self._changeset.player_xp_change += int(delta)

    def add_xp(self, amount: int) -> None:
        """Gives the protagonist XP (a negative amount takes XP away)."""
        self.modify_xp(amount)

    def give_item(
        self, item_id: str, name: Optional[str] = None, description: Optional[str] = None
    ) -> None:
        self._changeset.player_new_items.append(
            {
                "id": item_id,
                "name": name or item_id.replace("_", " ").title(),
                "description": description or "",
            }
        )

    def add_item(
        self, item_id: str, name: Optional[str] = None, description: Optional[str] = None
    ) -> None:
        """Alias for give_item()."""
        self.give_item(item_id, name, description)


class SceneProxy:
    """Safe proxy for scene inspection and transitions."""

    def __init__(
        self,
        current_scene_id: str,
        changeset: ScriptChangeset,
        npcs_mgr: EntityManagerProxy,
        objects_mgr: EntityManagerProxy,
    ):
        self._current_scene_id = current_scene_id
        self._changeset = changeset
        self._npcs_mgr = npcs_mgr
        self._objects_mgr = objects_mgr

    @property
    def id(self) -> str:
        return self._changeset.teleport_scene_id or self._current_scene_id

    @property
    def npcs(self) -> list[NPCProxy]:
        return [npc for npc in self._npcs_mgr.all() if npc.current_scene_id == self.id]

    @property
    def items(self) -> list[ObjectProxy]:
        return [obj for obj in self._objects_mgr.all() if obj.current_scene_id == self.id]

    def set_image_variant(self, variant: str, scene_id: Optional[str] = None) -> None:
        """Fixes a scene's image: ``dawn``, ``day``, ``dusk``, ``night`` or ``auto`` (the clock)."""
        wanted = str(variant or "").strip().lower()
        if wanted not in VARIANT_MODES:
            raise ValueError(f"set_image_variant must be one of {', '.join(VARIANT_MODES)}")
        self._changeset.scene_image_ops.append(
            {"scene_id": str(scene_id or self.id), "variant": wanted}
        )

    def teleport(self, target_scene_id: str) -> None:
        self._changeset.teleport_dynamic_request = None
        self._changeset.teleport_scene_id = target_scene_id

    def teleport_dynamic(
        self,
        theme_or_zone_id: str = "",
        theme: Optional[str] = None,
        *,
        zone_id: Optional[str] = None,
        max_depth: Optional[int] = None,
        danger_level: Optional[str] = None,
        max_npcs: Optional[int] = None,
        audio_mode: Optional[str] = None,
        cul_de_sac: Optional[bool] = None,
        instructions: Optional[str] = None,
        instructions_scope: Optional[str] = None,
        cluster_consistency: Optional[bool] = None,
        return_exit: bool = True,
        label: str = "Teleporter",
        fresh: bool = False,
    ) -> str:
        """Schedule a runtime transition into a generated dynamic scene and return its scene ID."""
        from backend.engine.world.dynamic_scene_schemas import build_dynamic_placeholder_scene_id

        origin_scene_id = self._current_scene_id
        if theme is not None:
            resolved_zone_id = str(zone_id or theme_or_zone_id or label or "teleporter").strip()
            resolved_theme = str(theme).strip()
            reference_key = str(zone_id or theme_or_zone_id or "").strip()
        elif zone_id is not None:
            resolved_zone_id = str(zone_id).strip() or "teleporter"
            resolved_theme = str(theme_or_zone_id or "").strip()
            reference_key = resolved_zone_id
        else:
            raw_arg = str(theme_or_zone_id or "").strip()
            resolved_zone_id = str(label or raw_arg or "teleporter").strip()
            resolved_theme = raw_arg
            reference_key = raw_arg

        if fresh:
            suffix = uuid.uuid4().hex[:4]
        else:
            digest_src = f"{origin_scene_id}:{resolved_zone_id}:{resolved_theme}".encode()
            suffix = hashlib.sha256(digest_src).hexdigest()[:4]

        target_scene_id = build_dynamic_placeholder_scene_id(resolved_zone_id, 1, 1, suffix=suffix)
        self._changeset.teleport_scene_id = target_scene_id
        self._changeset.teleport_dynamic_request = {
            "origin_scene_id": origin_scene_id,
            "target_scene_id": target_scene_id,
            "reference_key": reference_key,
            "zone_id": str(zone_id).strip() if zone_id is not None else "",
            "theme": resolved_theme,
            "max_depth": max_depth,
            "danger_level": danger_level,
            "max_npcs": max_npcs,
            "audio_mode": audio_mode,
            "cul_de_sac": cul_de_sac,
            "instructions": instructions,
            "instructions_scope": instructions_scope,
            "cluster_consistency": cluster_consistency,
            "return_exit": bool(return_exit),
            "label": str(label or "Teleporter").strip()[:100] or "Teleporter",
            "fresh": bool(fresh),
        }
        return target_scene_id

    def get_attribute(self, attr_name: str, default: Any = None) -> Any:
        k = f"__scene_attr_{self.id}_{attr_name}"
        if k in self._changeset.var_updates:
            return self._changeset.var_updates[k]
        return default

    def set_attribute(self, attr_name: str, val: Any) -> None:
        k = f"__scene_attr_{self.id}_{attr_name}"
        self._changeset.var_updates[k] = val


class ExitProxy:
    """Safe proxy for exit queries and lock/unlock mutations."""

    def __init__(self, exit_states: dict[str, Any], changeset: ScriptChangeset):
        self._exit_states = exit_states
        self._changeset = changeset

    def _key(self, from_scene_id: str, to_scene_id: str) -> str:
        return f"{from_scene_id}:{to_scene_id}"

    def is_locked(self, from_scene_id: str, to_scene_id: str) -> bool:
        k = self._key(from_scene_id, to_scene_id)
        # Check changeset overrides first
        for update in reversed(self._changeset.exit_updates):
            if (
                update.get("from_scene_id") == from_scene_id
                and update.get("to_scene_id") == to_scene_id
            ):
                return bool(update.get("is_locked", False))
        # Check session exit states
        st = self._exit_states.get(k, {})
        return bool(st.get("is_locked", False))

    def unlock(self, from_or_exit_id: str, to_scene_id: Optional[str] = None) -> None:
        if to_scene_id is not None:
            from_scene = from_or_exit_id
            to_scene = to_scene_id
        elif ":" in from_or_exit_id:
            from_scene, to_scene = from_or_exit_id.split(":", 1)
        else:
            from_scene = from_or_exit_id
            to_scene = ""
            for k in self._exit_states:
                if (
                    k.startswith(f"{from_or_exit_id}:")
                    or k.endswith(f":{from_or_exit_id}")
                    or k == from_or_exit_id
                ):
                    parts = k.split(":")
                    if len(parts) == 2:
                        from_scene, to_scene = parts[0], parts[1]
                        break

        self._changeset.exit_updates.append(
            {"from_scene_id": from_scene, "to_scene_id": to_scene, "is_locked": False}
        )

    def lock(
        self, from_or_exit_id: str, to_scene_id: Optional[str] = None, reason: Optional[str] = None
    ) -> None:
        if to_scene_id is not None:
            from_scene = from_or_exit_id
            to_scene = to_scene_id
            lock_reason = reason
        elif ":" in from_or_exit_id:
            from_scene, to_scene = from_or_exit_id.split(":", 1)
            lock_reason = reason
        else:
            from_scene = from_or_exit_id
            to_scene = ""
            lock_reason = reason
            for k in self._exit_states:
                if (
                    k.startswith(f"{from_or_exit_id}:")
                    or k.endswith(f":{from_or_exit_id}")
                    or k == from_or_exit_id
                ):
                    parts = k.split(":")
                    if len(parts) == 2:
                        from_scene, to_scene = parts[0], parts[1]
                        break

        self._changeset.exit_updates.append(
            {
                "from_scene_id": from_scene,
                "to_scene_id": to_scene,
                "is_locked": True,
                "lock_description": lock_reason or "The passage is barred.",
            }
        )

    def set_access(
        self, from_scene_id: str, to_scene_id: str, mode: str, text: Optional[str] = None
    ) -> None:
        """Overrules an exit's opening hours: ``open``, ``closed`` or ``auto`` (its own hours)."""
        wanted = str(mode or "").strip().lower()
        if wanted not in ACCESS_MODES:
            raise ValueError(f"set_access mode must be one of {', '.join(ACCESS_MODES)}")
        self._changeset.exit_access_ops.append(
            {
                "from_scene_id": from_scene_id,
                "to_scene_id": to_scene_id,
                "mode": wanted,
                "text": str(text or ""),
            }
        )


class EntityProxy:
    """Base proxy for a world entity (NPC or Object)."""

    def __init__(
        self,
        entity_id: str,
        entity_data: dict[str, Any],
        changeset: ScriptChangeset,
        current_player_scene_id: str = "",
        entity_mgr: Optional[EntityManagerProxy] = None,
    ):
        self._id = entity_id
        self._data = entity_data
        self._changeset = changeset
        self._current_player_scene_id = current_player_scene_id
        self._entity_mgr = entity_mgr

    @property
    def id(self) -> str:
        return self._id

    @property
    def name(self) -> str:
        return str(self._data.get("name", self._id))

    @property
    def current_scene_id(self) -> str:
        for move in reversed(self._changeset.entity_movements):
            if move.get("entity_id") == self._id:
                return str(move.get("to_scene_id"))
        return str(self._data.get("current_scene_id", ""))

    @property
    def is_with_player(self) -> bool:
        """True when the entity is in the player's current scene (or either scene is unknown)."""
        player_scene = self._changeset.teleport_scene_id or self._current_player_scene_id
        entity_scene = self.current_scene_id
        if not player_scene or not entity_scene:
            return True
        return entity_scene == player_scene

    @property
    def is_hidden(self) -> bool:
        for upd in reversed(self._changeset.entity_updates):
            if upd.get("entity_id") == self._id and "is_hidden" in upd:
                return bool(upd["is_hidden"])
        return bool(self._data.get("is_hidden", False))

    def set_hidden(self, hidden: bool) -> None:
        self._changeset.entity_updates.append({"entity_id": self._id, "is_hidden": bool(hidden)})

    def get_attribute(self, attr_name: str, default: Any = None) -> Any:
        for upd in reversed(self._changeset.entity_updates):
            if upd.get("entity_id") == self._id and attr_name in upd:
                return upd[attr_name]
        return self._data.get(attr_name, default)

    def set_attribute(self, attr_name: str, val: Any) -> None:
        self._changeset.entity_updates.append({"entity_id": self._id, attr_name: val})


class NPCProxy(
    EntityProxy,
    NPCPersonaMixin,
    NPCCombatGroupMixin,
    NPCCloneMixin,
    NPCDirectionMixin,
    NPCVitalsMixin,
    NPCStatusMixin,
    NPCVisibilityMixin,
    NPCMemoryMixin,
    NPCAttitudeMixin,
    NPCRoutineMixin,
    NPCSpawnMixin,
    ItemHolderMixin,
):
    """Safe proxy for Non-Player Characters."""

    @property
    def hp(self) -> int:
        for upd in reversed(self._changeset.entity_updates):
            if upd.get("entity_id") == self._id and "hp" in upd:
                return int(upd["hp"])
        return int(self._data.get("hp", 50))

    @hp.setter
    def hp(self, val: int) -> None:
        if self._data.get("is_killable") is False and int(val) < self.hp:
            # "NPC can be damaged" is off: assigning a lower HP is ignored too.
            return
        self._changeset.entity_updates.append({"entity_id": self._id, "hp": max(0, int(val))})

    @property
    def is_defeated(self) -> bool:
        for upd in reversed(self._changeset.entity_updates):
            if upd.get("entity_id") == self._id and "is_defeated" in upd:
                return bool(upd["is_defeated"])
        return bool(self._data.get("is_defeated", False))

    @is_defeated.setter
    def is_defeated(self, val: bool) -> None:
        self._changeset.entity_updates.append({"entity_id": self._id, "is_defeated": bool(val)})

    @property
    def inventory(self) -> list[Any]:
        for upd in reversed(self._changeset.entity_updates):
            if upd.get("entity_id") == self._id and "inventory" in upd:
                return list(upd["inventory"])
        return list(self._data.get("inventory") or [])

    def say(self, text: str) -> None:
        """Makes this NPC speak dialogue text; an NPC outside the player's scene stays silent."""
        if not self.is_with_player:
            logger.info(
                "[Script] %s is not in the player's scene; line not shown: %s", self._id, text
            )
            return
        clean_text = str(text).strip()
        formatted = f'{self.name}: "{clean_text}"'
        self._changeset.narrative_messages.append(formatted)

    def move_to(self, to_scene_id: str, spatial_position: Optional[str] = None) -> None:
        """Moves this NPC to another scene. Accepts 'current', 'here', 'player' or scene ID."""
        target_scene = to_scene_id
        if not target_scene or str(target_scene).strip().lower() in ("current", "here", "player"):
            target_scene = (
                self._changeset.teleport_scene_id
                or self._current_player_scene_id
                or self._data.get("current_scene_id", "")
            )
        self._changeset.entity_movements.append(
            {
                "entity_id": self._id,
                "to_scene_id": target_scene,
                "to_spatial_position": spatial_position or self._data.get("spatial_position", ""),
            }
        )

    def move_to_player(self, spatial_position: Optional[str] = None) -> None:
        """Moves this NPC directly into the protagonist's current scene."""
        self.move_to("current", spatial_position)

    def drop_item(
        self, item_id: str, scene_id: Optional[str] = None, spatial_position: Optional[str] = None
    ) -> Optional[dict[str, Any]]:
        """Moves an item from this NPC's inventory into a scene (defaults to NPC/player's current scene)."""
        iid = str(item_id).strip().upper()
        current_inv = self.inventory
        dropped_item = None
        new_inv = []
        for it in current_inv:
            this_id = str(it.get("id") if isinstance(it, dict) else it).strip().upper()
            if this_id == iid and dropped_item is None:
                dropped_item = it if isinstance(it, dict) else {"id": it, "name": it}
            else:
                new_inv.append(it)

        if not dropped_item:
            dropped_item = {"id": item_id, "name": item_id}

        target_scene = scene_id
        if not target_scene:
            target_scene = (
                self.current_scene_id
                or self._changeset.teleport_scene_id
                or self._current_player_scene_id
                or "START"
            )
        elif str(target_scene).strip().lower() in ("player", "current", "here"):
            target_scene = (
                self._changeset.teleport_scene_id
                or self._current_player_scene_id
                or self.current_scene_id
                or "START"
            )

        self._changeset.entity_updates.append({"entity_id": self._id, "inventory": new_inv})

        item_raw_id = dropped_item.get("id") if isinstance(dropped_item, dict) else item_id
        self._changeset.entity_movements.append(
            {
                "entity_id": item_raw_id,
                "to_scene_id": target_scene,
                "to_spatial_position": spatial_position or "",
            }
        )
        self._changeset.entity_updates.append(
            {
                "entity_id": item_raw_id,
                "current_scene_id": target_scene,
                "is_in_inventory": False,
                "is_hidden": False,
            }
        )
        return dropped_item

    def give_item(self, item_id_or_dict: Any) -> None:
        """Moves/adds an item from a scene into this NPC's inventory."""
        item_id = (
            item_id_or_dict.get("id") if isinstance(item_id_or_dict, dict) else str(item_id_or_dict)
        )
        item_data = (
            item_id_or_dict
            if isinstance(item_id_or_dict, dict)
            else {"id": item_id, "name": item_id}
        )

        current_inv = self.inventory
        if not any(
            str(i.get("id") if isinstance(i, dict) else i).strip().upper()
            == str(item_id).strip().upper()
            for i in current_inv
        ):
            current_inv.append(item_data)
            self._changeset.entity_updates.append({"entity_id": self._id, "inventory": current_inv})

        self._changeset.entity_updates.append(
            {
                "entity_id": item_id,
                "current_scene_id": "INVENTORY",
                "is_in_inventory": False,
                "is_hidden": True,
            }
        )

    def give_to_player(self, item_id: str) -> Optional[dict[str, Any]]:
        """Hands an item this NPC carries to the protagonist; returns None if the NPC lacks it."""
        taken, remaining = take_from_inventory(self.inventory, item_id)
        if taken is None:
            return None
        entity_data = self._entity_mgr.item_data(item_id) if self._entity_mgr else None
        entry = inventory_entry(taken, entity_data)
        self._changeset.entity_updates.append({"entity_id": self._id, "inventory": remaining})
        self._changeset.player_new_items.append(entry)
        self._changeset.entity_updates.append(
            {
                "entity_id": entry["id"],
                "current_scene_id": "INVENTORY",
                "is_in_inventory": True,
                "is_hidden": False,
            }
        )
        return entry

    def has_item(self, item_id: str) -> bool:
        """Checks if the NPC possesses the specified item."""
        iid = str(item_id).strip().upper()
        for it in self.inventory:
            if (
                isinstance(it, dict)
                and str(it.get("id", "")).strip().upper() == iid
                or isinstance(it, str)
                and it.strip().upper() == iid
            ):
                return True
        return False

    @property
    def is_killable(self) -> bool:
        """False when the editor's "NPC can be damaged" is off (or the game switched it off)."""
        return self._data.get("is_killable") is not False

    def kill(self, drop_inventory: bool = True) -> None:
        """Kills this NPC, setting HP to 0 and marking them defeated.

        An NPC that cannot be damaged stays alive; the chat reports the ignored kill.
        """
        if not self.is_killable:
            from backend.engine.scripting.runner import SCRIPT_ERROR_PREFIX

            self._changeset.system_messages.append(
                f"{SCRIPT_ERROR_PREFIX} in 'tw.npcs.kill': {self.name} cannot be damaged "
                "('NPC can be damaged' is off), so the kill was ignored."
            )
            return
        self.hp = 0
        self.is_defeated = True
        self._changeset.entity_updates.append({"entity_id": self._id, "hp": 0, "is_defeated": True})
        if drop_inventory:
            for it in list(self.inventory):
                iid = it.get("id") if isinstance(it, dict) else it
                if iid:
                    self.drop_item(str(iid))

    def die(self) -> None:
        """Alias for kill()."""
        self.kill()

    def attack(self) -> None:
        """Makes this NPC attack the protagonist; turn-based combat starts after the turn."""
        if self._id not in self._changeset.npc_attack_requests:
            self._changeset.npc_attack_requests.append(self._id)

    def modify_hp(self, delta: int) -> None:
        if not self.is_killable and int(delta) < 0:
            # "NPC can be damaged" is off: every HP loss is blocked.
            return
        new_hp = max(0, self.hp + int(delta))
        self.hp = new_hp
        if new_hp == 0 and not self.is_defeated and self.is_killable:
            self.kill()


class ObjectProxy(
    EntityProxy, ItemOpsMixin, ItemHolderMixin, ItemTagsMixin, ItemResourceMixin, ItemStackMixin
):
    """Safe proxy for world objects, switches, and containers."""

    @property
    def switch_state(self) -> Optional[str]:
        for upd in reversed(self._changeset.entity_updates):
            if upd.get("entity_id") == self._id and "switch_state" in upd:
                return str(upd["switch_state"]).strip().upper()
        session_st = self._data.get("switch_state")
        if session_st is not None and str(session_st).strip():
            return str(session_st).strip().upper()
        from backend.engine.interaction.switch_service import SwitchService

        cfg = SwitchService.resolve_switch_config(self._data)
        if cfg:
            init = cfg.get("initial_state")
            if init and str(init).strip():
                return str(init).strip().upper()
            states = cfg.get("states")
            if isinstance(states, list) and states:
                return str(states[0]).strip().upper()
        return None

    @switch_state.setter
    def switch_state(self, val: str) -> None:
        self.set_state(val)

    @property
    def state(self) -> Optional[str]:
        """Alias for switch_state."""
        return self.switch_state

    @state.setter
    def state(self, val: str) -> None:
        self.set_state(val)

    @property
    def label(self) -> str:
        """In-game text of the current switch state (its label, or the ID); "" for non-switches."""
        from backend.engine.interaction.switch_service import SwitchService
        from backend.engine.interaction.switch_states import state_label

        current = self.switch_state
        if current is None:
            return ""
        return state_label(SwitchService.resolve_switch_config(self._data), current)

    def get_state(self) -> Optional[str]:
        """Returns the current switch state."""
        return self.switch_state

    def is_state(self, target_state: str) -> bool:
        """Checks if the switch is in the target state."""
        curr = self.switch_state
        return curr is not None and curr == str(target_state).strip().upper()

    def set_state(self, state: str, apply_outcomes: bool = True) -> None:
        """Sets the switch state directly."""
        SwitchProxy(self._id, self._data, self._changeset).set_state(
            state, apply_outcomes=apply_outcomes
        )

    @property
    def disabled_states(self) -> list[str]:
        """Returns the list of currently disabled/locked state IDs for this switch."""
        return SwitchProxy(self._id, self._data, self._changeset).disabled_states

    def is_state_disabled(self, target_state: str) -> bool:
        """Returns True if target_state is currently disabled/locked."""
        return SwitchProxy(self._id, self._data, self._changeset).is_state_disabled(target_state)

    def is_state_enabled(self, target_state: str) -> bool:
        """Returns True if target_state is currently enabled/unlocked."""
        return SwitchProxy(self._id, self._data, self._changeset).is_state_enabled(target_state)

    def disable_state(self, *states: str) -> None:
        """Disables/locks one or more switch states."""
        SwitchProxy(self._id, self._data, self._changeset).disable_state(*states)

    def enable_state(self, *states: str) -> None:
        """Enables/unlocks one or more switch states."""
        SwitchProxy(self._id, self._data, self._changeset).enable_state(*states)

    def set_state_enabled(self, state: str, enabled: bool) -> None:
        """Enables or disables a single switch state."""
        SwitchProxy(self._id, self._data, self._changeset).set_state_enabled(state, enabled)

    @property
    def status_text(self) -> str:
        """Returns the status/hint text shown on this switch or container-switch."""
        return SwitchProxy(self._id, self._data, self._changeset).status_text

    @status_text.setter
    def status_text(self, text: str) -> None:
        self.set_status_text(text)

    def set_status_text(self, text: str) -> None:
        """Sets the status/hint text shown on this switch or container-switch."""
        SwitchProxy(self._id, self._data, self._changeset).set_status_text(text)

    def clear_status_text(self) -> None:
        """Clears the status/hint text shown on this switch or container-switch."""
        SwitchProxy(self._id, self._data, self._changeset).clear_status_text()

    def flip(self, target_state: Optional[str] = None) -> str:
        """Flips/toggles the switch. Returns the new state."""
        from backend.engine.interaction.switch_service import SwitchService

        cfg = SwitchService.resolve_switch_config(self._data)
        states = [str(s).strip().upper() for s in cfg.get("states", []) if str(s).strip()] or [
            "OFF",
            "ON",
        ]
        curr = self.switch_state or states[0]
        if target_state is not None and str(target_state).strip():
            new_target = str(target_state).strip().upper()
        else:
            try:
                idx = states.index(curr)
                new_target = states[(idx + 1) % len(states)]
            except ValueError:
                new_target = states[1] if states[0] == curr else states[0]
        self.set_state(new_target)
        return new_target

    def toggle(self) -> str:
        """Toggles the switch between states."""
        return self.flip()

    @property
    def is_switch(self) -> bool:
        """Returns True if this entity is configured as a switch."""
        from backend.engine.interaction.switch_service import SwitchService

        return str(self._data.get("item_type") or "").strip().upper() in {
            "SWITCH",
            "CONTAINER_SWITCH",
        } or bool(SwitchService.resolve_switch_config(self._data))

    @property
    def min_items(self) -> Optional[int]:
        """Configured minimum item count for a container, or None if not set."""
        meta = self._data.get("metadata_json")
        raw = self._data.get("min_items")
        if raw is None and isinstance(meta, dict):
            raw = meta.get("min_items")
        return int(raw) if isinstance(raw, (int, float)) and int(raw) > 0 else None

    @property
    def max_items(self) -> Optional[int]:
        """Configured maximum item capacity for a container, or None if unlimited."""
        meta = self._data.get("metadata_json")
        raw = self._data.get("max_items")
        if raw is None and isinstance(meta, dict):
            raw = meta.get("max_items")
        return int(raw) if isinstance(raw, (int, float)) and int(raw) > 0 else None

    @property
    def is_full(self) -> bool:
        """True if this container has a max_items limit and has reached it."""
        limit = self.max_items
        return limit is not None and len(self.item_ids) >= limit

    @property
    def has_min_items(self) -> bool:
        """True if this container has at least min_items inside (or no min_items limit)."""
        req = self.min_items
        return req is None or len(self.item_ids) >= req

    @property
    def is_locked(self) -> bool:
        for upd in reversed(self._changeset.entity_updates):
            if upd.get("entity_id") == self._id and "locked" in upd:
                return bool(upd["locked"])
        if isinstance(self._data.get("locked"), bool):
            return self._data["locked"]
        if isinstance(self._data.get("is_locked"), bool):
            return self._data["is_locked"]
        meta = self._data.get("metadata_json")
        if isinstance(meta, dict) and isinstance(meta.get("locked"), bool):
            return meta["locked"]
        return False

    def unlock(self) -> None:
        self._changeset.entity_updates.append({"entity_id": self._id, "locked": False})

    def lock(self) -> None:
        self._changeset.entity_updates.append({"entity_id": self._id, "locked": True})

    def move_to_scene(self, scene_id: str, spatial_position: Optional[str] = None) -> None:
        """Moves this item into a scene (accepts 'current' for protagonist scene)."""
        target_scene = scene_id
        if not target_scene or str(target_scene).strip().lower() in ("current", "here", "player"):
            target_scene = (
                self._changeset.teleport_scene_id or self._current_player_scene_id or "START"
            )
        mover = self._item_mover()
        if mover and mover.item_id(self._id):
            # Leaving the inventory, an NPC or a container: the old holder must let go.
            mover.detach(self._id)
        self._changeset.entity_movements.append(
            {
                "entity_id": self._id,
                "to_scene_id": target_scene,
                "to_spatial_position": spatial_position or "",
            }
        )
        self._changeset.entity_updates.append(
            {
                "entity_id": self._id,
                "current_scene_id": target_scene,
                "is_in_inventory": False,
                "is_hidden": False,
            }
        )

    def give_to_npc(self, npc_id: str) -> None:
        """Transfers this item into an NPC's inventory."""
        mover = self._item_mover()
        if mover and mover.to_npc(self._id, npc_id):
            return
        if self._entity_mgr:
            self._entity_mgr.give_item(npc_id, self._data or {"id": self._id, "name": self.name})


class EntityManagerProxy:
    """Access point for querying NPCs or objects."""

    def __init__(
        self,
        entities: dict[str, dict[str, Any]],
        changeset: ScriptChangeset,
        proxy_cls: type[EntityProxy],
        current_player_scene_id: str = "",
        item_entities: Optional[dict[str, dict[str, Any]]] = None,
    ):
        self._entities = entities
        self._changeset = changeset
        self._proxy_cls = proxy_cls
        self._current_player_scene_id = current_player_scene_id
        # World items NPC proxies may hand over (keyed by entity ID).
        self._item_entities = item_entities or {}

    def item_data(self, item_id: str) -> Optional[dict[str, Any]]:
        """Returns a world item's entity data (case-insensitive ID match)."""
        target = str(item_id).strip().upper()
        return next(
            (data for eid, data in self._item_entities.items() if str(eid).upper() == target),
            None,
        )

    def get(self, entity_id: str) -> EntityProxy:
        if entity_id in self._entities:
            return self._proxy_cls(
                entity_id,
                self._entities[entity_id],
                self._changeset,
                self._current_player_scene_id,
                self,
            )
        target_upper = str(entity_id).strip().upper()
        for eid, data in self._entities.items():
            if str(eid).strip().upper() == target_upper:
                return self._proxy_cls(
                    eid, data, self._changeset, self._current_player_scene_id, self
                )
        target_lower = str(entity_id).strip().lower()
        for eid, data in self._entities.items():
            if str(data.get("name", "")).strip().lower() == target_lower:
                return self._proxy_cls(
                    eid, data, self._changeset, self._current_player_scene_id, self
                )
        # Unknown ID: hand out a detached proxy so the script keeps running, but make the
        # likely typo visible, since its changes target an entity that does not exist.
        logger.warning(
            "[Script Warning] Unknown entity ID '%s'; changes made through it have no effect.",
            entity_id,
        )
        return self._proxy_cls(
            entity_id,
            {"id": entity_id, "name": entity_id},
            self._changeset,
            self._current_player_scene_id,
            self,
        )

    def all(self) -> list[EntityProxy]:
        return [self.get(eid) for eid in self._entities]

    def exists(self, entity_id: str) -> bool:
        if entity_id in self._entities:
            return True
        target_upper = str(entity_id).strip().upper()
        return any(str(eid).strip().upper() == target_upper for eid in self._entities)

    def say(self, entity_id: str, text: str) -> None:
        """Makes an NPC speak dialogue text."""
        ent = self.get(entity_id)
        if isinstance(ent, NPCProxy):
            ent.say(text)
        elif getattr(ent, "is_with_player", True):
            clean_text = str(text).strip()
            self._changeset.narrative_messages.append(f'{ent.name}: "{clean_text}"')

    def move(
        self, entity_id: str, to_scene_id: str, spatial_position: Optional[str] = None
    ) -> None:
        """Moves an entity or NPC to another scene. Accepts 'current' for protagonist's scene."""
        ent = self.get(entity_id)
        if isinstance(ent, NPCProxy):
            ent.move_to(to_scene_id, spatial_position)
        else:
            target_scene = to_scene_id
            if not target_scene or str(target_scene).strip().lower() in (
                "current",
                "here",
                "player",
            ):
                target_scene = (
                    self._changeset.teleport_scene_id or self._current_player_scene_id or ""
                )
            self._changeset.entity_movements.append(
                {
                    "entity_id": entity_id,
                    "to_scene_id": target_scene,
                    "to_spatial_position": spatial_position or "",
                }
            )

    def move_to_player(self, entity_id: str, spatial_position: Optional[str] = None) -> None:
        """Moves an entity or NPC into the protagonist's current scene."""
        self.move(entity_id, "current", spatial_position)

    def drop_item(
        self,
        npc_id: str,
        item_id: str,
        scene_id: Optional[str] = None,
        spatial_position: Optional[str] = None,
    ) -> None:
        """Transfers an item from an NPC's inventory to a scene."""
        ent = self.get(npc_id)
        if isinstance(ent, NPCProxy):
            ent.drop_item(item_id, scene_id, spatial_position)

    def give_item(self, npc_id: str, item_id_or_dict: Any) -> None:
        """Transfers an item from a scene into an NPC's inventory."""
        ent = self.get(npc_id)
        if isinstance(ent, NPCProxy):
            ent.give_item(item_id_or_dict)

    def give_to_player(self, npc_id: str, item_id: str) -> Optional[dict[str, Any]]:
        """Hands an item from an NPC's inventory to the protagonist (None if the NPC lacks it)."""
        ent = self.get(npc_id)
        return ent.give_to_player(item_id) if isinstance(ent, NPCProxy) else None

    def kill(self, entity_id: str, drop_inventory: bool = True) -> None:
        """Kills an NPC by entity ID."""
        ent = self.get(entity_id)
        if isinstance(ent, NPCProxy):
            ent.kill(drop_inventory=drop_inventory)

    def attack(self, entity_id: str) -> None:
        """Makes an NPC attack the protagonist (combat starts after the turn)."""
        ent = self.get(entity_id)
        if isinstance(ent, NPCProxy):
            ent.attack()


class NPCManagerProxy(
    NPCPersonaManagerMixin,
    NPCCombatGroupManagerMixin,
    NPCCloneManagerMixin,
    NPCDirectionManagerMixin,
    NPCVitalsManagerMixin,
    NPCVisibilityManagerMixin,
    NPCMemoryManagerMixin,
    NPCAttitudeManagerMixin,
    NPCConversationManagerMixin,
    NPCRoutineManagerMixin,
    NPCSpawnManagerMixin,
    EntityManagerProxy,
):
    """``tw.npcs``: entity access plus the NPC persona, directed-speech and vitals shortcuts."""

    mover: Optional[ItemMover] = None

    def load_time_records(self, routines: Any, npc_pool: Any, context: Any) -> None:
        """Daily routines and the NPC pool; both read the clock of ``context``."""
        self.load_routines(routines, context)
        self.load_npc_pool(npc_pool, context)


class ObjectManagerProxy(
    ItemManagerMixin,
    ItemTagLookupMixin,
    ItemResourceManagerMixin,
    ItemStackManagerMixin,
    EntityManagerProxy,
):
    """``tw.objects`` / ``tw.items``: entity access plus clone, destroy and item transfers."""


class StoryFlagsProxy:
    """Safe proxy for persistent story flags."""

    def __init__(self, initial_flags: dict[str, Any], changeset: ScriptChangeset):
        self._flags = dict(initial_flags)
        self._changeset = changeset

    def get(self, key: str, default: Any = False) -> Any:
        flag_key = f"__flag_{key}"
        if key in self._changeset.story_flag_updates:
            return self._changeset.story_flag_updates[key]
        if flag_key in self._changeset.var_updates:
            return self._changeset.var_updates[flag_key]
        if key in self._changeset.var_updates:
            return self._changeset.var_updates[key]
        return self._flags.get(key, default)

    def set(self, key: str, val: Any = True) -> None:
        self._changeset.var_updates[f"__flag_{key}"] = val
        self._changeset.var_updates[key] = val
        self._changeset.story_flag_updates[key] = val

    def __getitem__(self, key: str) -> Any:
        return self.get(key)

    def __setitem__(self, key: str, val: Any) -> None:
        self.set(key, val)


class VarsProxy:
    """Safe proxy for persistent story variables and custom flags."""

    def __init__(
        self,
        initial_vars: dict[str, Any],
        changeset: ScriptChangeset,
        story_flags: Optional[dict[str, Any]] = None,
    ):
        self._vars = dict(initial_vars)
        self._story_flags = dict(story_flags or {})
        self._changeset = changeset

    def get(self, key: str, default: Any = None) -> Any:
        if key in self._changeset.var_updates:
            val = self._changeset.var_updates[key]
            return default if val is None else val
        if key in self._vars:
            val = self._vars[key]
            return default if val is None else val
        if key in self._story_flags:
            val = self._story_flags[key]
            return default if val is None else val
        return default

    def set(self, key: str, val: Any) -> None:
        self._changeset.var_updates[key] = val

    def has(self, key: str) -> bool:
        if key in self._changeset.var_updates:
            return self._changeset.var_updates[key] is not None
        if key in self._vars:
            return self._vars[key] is not None
        if key in self._story_flags:
            return self._story_flags[key] is not None
        return False

    def delete(self, key: str) -> None:
        self.set(key, None)

    def pop(self, key: str, default: Any = None) -> Any:
        val = self.get(key, default)
        self.delete(key)
        return val

    def __contains__(self, key: str) -> bool:
        return self.has(key)

    def __getitem__(self, key: str) -> Any:
        return self.get(key)

    def __setitem__(self, key: str, val: Any) -> None:
        self.set(key, val)

    def __delitem__(self, key: str) -> None:
        self.delete(key)


class StoryProxy:
    """Safe proxy for narrative messages and action rejections."""

    def __init__(
        self,
        changeset: ScriptChangeset,
        is_debug_enabled: bool = False,
        image: Optional[ImageProxy] = None,
    ):
        self._changeset = changeset
        self._is_debug_enabled = is_debug_enabled
        self._image = image or ImageProxy(None, changeset, is_debug_enabled=is_debug_enabled)

    def narrate(self, message: str) -> None:
        """Emits GM narration as if told by the Game Master."""
        self._changeset.narrative_messages.append(str(message).strip())

    def narrate_raw(self, message: str) -> None:
        """Emits GM narration shown verbatim: no dialogue, voice-tag or bold parsing."""
        text = str(message).strip()
        self._changeset.narrative_messages.append(ScriptMessage(text, role="assistant", raw=True))

    def show_message(self, message: str) -> None:
        """Deprecated alias for narrate(), kept for existing adventures."""
        self.narrate(message)

    def message(self, message: str) -> None:
        """Deprecated alias for narrate(), kept for existing adventures."""
        self.narrate(message)

    def system_message(self, message: str) -> None:
        """Emits a system notification message."""
        self._changeset.system_messages.append(str(message).strip())

    def show_image(self, image_url: str, caption: str = "") -> None:
        """Shortcut for tw.image.show(). Posts an image to the story feed."""
        self._image.show(image_url, caption)

    def generate_image(
        self,
        prompt: str,
        model: str = "simple",
        apply_style: bool = True,
        show_in_chat: bool = True,
        caption: str = "",
    ) -> str:
        """Shortcut for tw.image.generate(). Returns the image URL or ""."""
        return self._image.generate(prompt, model, apply_style, show_in_chat, caption)

    def system(self, message: str) -> None:
        """Alias for system_message()."""
        self.system_message(message)

    def direct(self, instruction: str, after: Any = None, after_args: Any = None) -> None:
        """Gives the GM a soft direction for its next narration (used once, then dropped).

        ``after`` names an init-script function that runs once that narration is done, called
        with ``after_args`` as keyword arguments.
        """
        queue_direction(self._changeset, clean_direction(instruction), after, after_args)

    def skip_narration(self) -> None:
        """No automatic GM narration (and no TTS for it) in the next narration pass.

        E.g. while an audio track plays that must not be talked over. Script messages
        (``narrate``, ``system``) are still shown.
        """
        self._changeset.skip_narration = True

    def debug(self, *args: Any, sep: str = " ") -> None:
        """Emits an in-game debug notification if debug mode is active."""
        if not self._is_debug_enabled:
            return
        msg = sep.join(str(a) for a in args).strip()
        formatted = f"[DEBUG: Script] {msg}" if not msg.startswith("[DEBUG") else msg
        self._changeset.system_messages.append(formatted)

    def reject_action(self, reason: str) -> None:
        self._changeset.rejected_actions.append(str(reason).strip())


class LogProxy:
    """Safe proxy for server console logging and in-game debug notifications."""

    def __init__(self, changeset: ScriptChangeset, is_debug_enabled: bool = False):
        self._changeset = changeset
        self._is_debug_enabled = is_debug_enabled

    def __call__(self, *args: Any, sep: str = " ") -> None:
        """Shortcut: tw.log(...) logs directly to server console."""
        self.info(*args, sep=sep)

    def log(self, *args: Any, sep: str = " ") -> None:
        """Alias for info(), matching console.log semantics."""
        self.info(*args, sep=sep)

    def info(self, *args: Any, sep: str = " ") -> None:
        """Outputs an informational log message to the server console."""
        msg = sep.join(str(a) for a in args)
        logger.info(f"[Script Log] {msg}")

    def warn(self, *args: Any, sep: str = " ") -> None:
        """Outputs a warning log message to the server console."""
        msg = sep.join(str(a) for a in args)
        logger.warning(f"[Script Warning] {msg}")

    def warning(self, *args: Any, sep: str = " ") -> None:
        """Alias for warn()."""
        self.warn(*args, sep=sep)

    def error(self, *args: Any, sep: str = " ") -> None:
        """Outputs an error log message to the server console."""
        msg = sep.join(str(a) for a in args)
        logger.error(f"[Script Error] {msg}")

    def debug(self, *args: Any, sep: str = " ", in_game: bool = False) -> None:
        """
        Outputs a debug log message to the server console.
        If in_game=True (or called via tw.debug), also emits an in-game notification
        when debug mode is active.
        """
        msg = sep.join(str(a) for a in args)
        logger.debug(f"[Script Debug] {msg}")
        if in_game:
            self.in_game(*args, sep=sep)

    def in_game(self, *args: Any, sep: str = " ") -> None:
        """
        Emits an in-game debug notification ([DEBUG: Script] ...).
        Only added to in-game chat when debug mode is enabled for the session.
        """
        if not self._is_debug_enabled:
            return
        msg = sep.join(str(a) for a in args).strip()
        formatted = f"[DEBUG: Script] {msg}" if not msg.startswith("[DEBUG") else msg
        self._changeset.system_messages.append(formatted)


class MemoriesProxy:
    """Safe proxy for world memories."""

    def __init__(self, changeset: ScriptChangeset):
        self._changeset = changeset

    def add(
        self,
        description: str,
        scope: str = "global",
        emotion: str = "neutral",
        npc_id: Optional[str] = None,
    ) -> None:
        """Records a lasting consequence; with ``npc_id`` it is only shown while that NPC is present."""
        self._changeset.new_memories.append(
            {
                "description": str(description).strip(),
                "scope": scope if scope in ("local", "global") else "global",
                "emotion": emotion if emotion in ("positive", "negative", "neutral") else "neutral",
                "npc_id": str(npc_id).strip().upper() if npc_id else None,
            }
        )


class GameProxy(FastTravelMixin):
    """Safe proxy for game outcome and victory/defeat criteria."""

    def __init__(
        self,
        changeset: ScriptChangeset,
        in_game_time: int = 0,
        clock: Optional[TimeProxy] = None,
        respawn: Optional[dict[str, Any]] = None,
        travel: Optional[dict[str, Any]] = None,
    ):
        self._changeset = changeset
        self._init_travel(travel)
        self.in_game_time = in_game_time
        self._clock = clock
        record = respawn if isinstance(respawn, dict) else {}
        self._respawn_point = record.get("point") or None
        self._respawns = int(record.get("count") or 0)

    @property
    def respawn_point(self) -> Optional[str]:
        """Scene the protagonist wakes up in after falling to 0 HP (None = the start scene)."""
        if self._changeset.respawn_point is not None:
            return self._changeset.respawn_point or None
        return self._respawn_point

    @property
    def respawns(self) -> int:
        """How often the protagonist has been revived in this session (respawn mode)."""
        return self._respawns

    def set_respawn_point(self, scene_id: Optional[str] = None) -> None:
        """Sets the revival point (respawn mode); None or "" falls back to the start scene."""
        self._changeset.respawn_point = str(scene_id or "").strip().upper()

    @property
    def time(self) -> int:
        """Elapsed in-game minutes; same as tw.time.now (includes this script's changes)."""
        return self._clock.now if self._clock is not None else self.in_game_time

    def win(self, reason: Optional[str] = None) -> None:
        self._changeset.game_completed = True
        self._changeset.status_note = reason or "Victory has been achieved!"

    def game_won(self, reason: Optional[str] = None) -> None:
        """Alias for win(). Concludes adventure with victory."""
        self.win(reason)

    def game_over(self, reason: Optional[str] = None) -> None:
        self._changeset.game_over = True
        self._changeset.status_note = reason or "Game Over."

    def set_completed_condition(self, condition: str) -> None:
        self._changeset.completed_condition_override = str(condition).strip()

    def set_gameover_condition(self, condition: str) -> None:
        self._changeset.gameover_condition_override = str(condition).strip()

    def set_completed_guard_expression(self, expression: str) -> None:
        self._changeset.completed_guard_expression_override = str(expression).strip()

    def set_gameover_guard_expression(self, expression: str) -> None:
        self._changeset.gameover_guard_expression_override = str(expression).strip()


class TurnProxy:
    """Safe proxy for current turn details (``tw.turn``)."""

    def __init__(
        self,
        player_message: str = "",
        language: Optional[str] = None,
    ):
        self._player_message = str(player_message or "").strip()
        self._language = str(language or "").strip() if language else None

    @property
    def player_message(self) -> str:
        """The verbatim or normalized text of the player's message in the current turn."""
        return self._player_message

    @property
    def message(self) -> str:
        """Alias for ``player_message``."""
        return self._player_message

    @property
    def language(self) -> Optional[str]:
        """The language code of the current turn (e.g. 'en', 'de'), if set."""
        return self._language


class QuestsProxy:
    """Safe proxy for quest state."""

    def __init__(self, quests: list[dict[str, Any]], changeset: ScriptChangeset):
        self._quests = {q.get("id"): q for q in quests if isinstance(q, dict) and q.get("id")}
        self._changeset = changeset

    def complete(self, quest_id: str) -> None:
        if quest_id not in self._changeset.completed_quest_ids:
            self._changeset.completed_quest_ids.append(quest_id)

    def fail(self, quest_id: str) -> None:
        if quest_id not in self._changeset.failed_quest_ids:
            self._changeset.failed_quest_ids.append(quest_id)

    def is_completed(self, quest_id: str) -> bool:
        if quest_id in self._changeset.completed_quest_ids:
            return True
        q = self._quests.get(quest_id)
        return bool(q and q.get("status") == "completed")


class AwardsProxy:
    """Safe proxy for award unlocking."""

    def __init__(self, changeset: ScriptChangeset):
        self._changeset = changeset

    def grant(self, award_key: str) -> None:
        if award_key not in self._changeset.granted_award_keys:
            self._changeset.granted_award_keys.append(award_key)


class SequencesProxy:
    """Safe proxy for sequence progression and inspection."""

    def __init__(
        self,
        changeset: ScriptChangeset,
        active_sequence_id: Optional[str] = None,
        sequences: Optional[list[dict[str, Any]]] = None,
        vars_proxy: Optional[Any] = None,
        progression_mode: str = "linear",
    ):
        self._changeset = changeset
        self._sequences = [s for s in (sequences or []) if isinstance(s, dict)]
        self._active_sequence_id = active_sequence_id
        self._vars_proxy = vars_proxy
        self._progression_mode = (
            "dynamic" if str(progression_mode or "").strip().lower() == "dynamic" else "linear"
        )
        self._completed_ids: set[str] = set()
        if self._vars_proxy:
            raw_completed = self._vars_proxy.get("__completed_sequences__", [])
            if isinstance(raw_completed, (list, set, tuple)):
                self._completed_ids.update(str(x).strip().upper() for x in raw_completed)
            for k in getattr(self._vars_proxy, "_data", {}):
                if k.startswith("__seq_completed_") and k.endswith("__"):
                    seq_key = k[len("__seq_completed_") : -2]
                    if self._vars_proxy.get(k):
                        self._completed_ids.add(seq_key.strip().upper())
        cleared = bool(self._vars_proxy and self._vars_proxy.get(CLEARED_VAR, False))
        is_linear = self._progression_mode == "linear"
        if not self._active_sequence_id and self._sequences and is_linear and not cleared:
            self._active_sequence_id = self._sequences[0].get("id")

    @property
    def progression_mode(self) -> str:
        """Progression mode of sequences: 'linear' or 'dynamic'."""
        return self._progression_mode

    def clear(self) -> None:
        """Leaves no sequence active: nothing is completed, no XP, no end script or text.

        A sequence this script already ended stays ended.
        """
        self._changeset.sequence_start_id = None
        self._changeset.sequence_advance = False
        self._changeset.sequence_cleared = True
        self._active_sequence_id = None

    @property
    def id(self) -> Optional[str]:
        """ID of the currently active sequence, or None."""
        return self.get_active_id()

    @property
    def title(self) -> Optional[str]:
        """Title of the currently active sequence, or None."""
        seq = self.get_active()
        return seq.get("title") if seq else None

    @property
    def active_id(self) -> Optional[str]:
        """ID of the currently active sequence, or None."""
        return self.get_active_id()

    @property
    def active(self) -> Optional[dict[str, Any]]:
        """Dictionary of the currently active sequence, or None."""
        return self.get_active()

    @property
    def current(self) -> Optional[dict[str, Any]]:
        """Alias for active sequence dictionary."""
        return self.get_active()

    def get_active(self) -> Optional[dict[str, Any]]:
        """Returns the dictionary of the currently active sequence, or None."""
        cur_id = self.get_active_id()
        if not cur_id:
            return None
        for s in self._sequences:
            if str(s.get("id", "")).strip().upper() == cur_id.strip().upper():
                return dict(s)
        return {"id": cur_id}

    def get_active_id(self) -> Optional[str]:
        """Returns the ID of the currently active sequence, or None."""
        if self._changeset.sequence_completed and not self._changeset.sequence_advance:
            return None
        if self._changeset.sequence_start_id is not None:
            return self._changeset.sequence_start_id
        return self._active_sequence_id

    def is_active(self, sequence_id: str) -> bool:
        """Returns True if the given sequence_id is the currently active sequence."""
        if not sequence_id:
            return False
        cur_id = self.get_active_id()
        if not cur_id:
            return False
        return cur_id.strip().upper() == str(sequence_id).strip().upper()

    def is_completed(self, sequence_id: str) -> bool:
        """Returns True if the specified sequence has been completed."""
        clean = str(sequence_id or "").strip().upper()
        if not clean:
            return False
        if clean in self._completed_ids:
            return True
        if clean in (str(x).upper() for x in self._changeset.completed_sequence_ids):
            return True
        if self._vars_proxy:
            var_key = f"__seq_completed_{clean}__"
            if self._vars_proxy.get(var_key, False):
                return True
        return False

    def all(self) -> list[dict[str, Any]]:
        """Returns a list of all sequences in the adventure."""
        return [dict(s) for s in self._sequences]

    def start(self, sequence_id: str) -> None:
        """
        Starts the sequence with the given sequence_id.
        Sets it as the single active sequence.
        """
        clean_id = str(sequence_id or "").strip()
        if not clean_id:
            return
        if str(self.get_active_id() or "").strip().upper() == clean_id.upper():
            return
        matched_id = clean_id
        for s in self._sequences:
            if str(s.get("id", "")).strip().upper() == clean_id.upper():
                matched_id = s.get("id", clean_id)
                break
        self._changeset.sequence_start_id = matched_id
        self._active_sequence_id = matched_id

    def end(self, sequence_id: Optional[str] = None, advance: Optional[bool] = None) -> None:
        """
        Ends the active sequence (or the specified sequence if active).
        If advance=True, advances to the next sequence.
        If advance=False, clears the active sequence.
        When advance is omitted: defaults to True in linear mode, and False in dynamic mode.
        """
        should_advance = (self._progression_mode == "linear") if advance is None else bool(advance)
        clean_id = str(sequence_id).strip() if sequence_id else None
        ended_id = clean_id or self.get_active_id()
        if not ended_id and self._changeset.sequence_cleared:
            return
        self._changeset.sequence_cleared = False
        if ended_id:
            norm_ended = str(ended_id).strip().upper()
            self._completed_ids.add(norm_ended)
            if norm_ended not in self._changeset.completed_sequence_ids:
                self._changeset.completed_sequence_ids.append(norm_ended)
            self._changeset.var_updates[f"__seq_completed_{norm_ended}__"] = True

        self._changeset.sequence_completed = True
        self._changeset.sequence_end_id = clean_id
        self._changeset.sequence_advance = should_advance
        if not should_advance:
            self._changeset.sequence_start_id = None
            self._active_sequence_id = None
        elif self._sequences:
            cur_id = self.get_active_id()
            idx = -1
            for i, s in enumerate(self._sequences):
                if str(s.get("id", "")).strip().upper() == str(cur_id or "").strip().upper():
                    idx = i
                    break
            if idx >= 0 and idx + 1 < len(self._sequences):
                self._active_sequence_id = self._sequences[idx + 1].get("id")
            else:
                self._active_sequence_id = None

    def complete(self, sequence_id: Optional[str] = None, advance: Optional[bool] = None) -> None:
        """Alias for end(). Advances in linear mode, finishes without advance in dynamic mode."""
        self.end(sequence_id=sequence_id, advance=advance)

    def complete_current(self, advance: Optional[bool] = None) -> None:
        """Alias for end(None)."""
        self.end(sequence_id=None, advance=advance)

    def advance(self) -> None:
        """Advances to the next sequence."""
        self.end(sequence_id=None, advance=True)


class DiceProxy:
    """Safe proxy for dice rolls."""

    def roll(self, dice_spec: Any = 20) -> int:
        if isinstance(dice_spec, int):
            return random.randint(1, max(1, dice_spec))
        target_str = str(dice_spec or "20").strip().lower()
        if target_str.isdigit():
            return random.randint(1, max(1, int(target_str)))
        match = re.match(r"^(\d+)?d(\d+)(?:([+-])(\d+))?$", target_str)
        if not match:
            return random.randint(1, 20)
        num = int(match.group(1) or 1)
        sides = int(match.group(2))
        sign = match.group(3)
        mod = int(match.group(4) or 0)
        total = sum(random.randint(1, sides) for _ in range(min(num, 20)))
        if sign == "+":
            total += mod
        elif sign == "-":
            total -= mod
        return total

    def d4(self) -> int:
        return random.randint(1, 4)

    def d6(self) -> int:
        return random.randint(1, 6)

    def d8(self) -> int:
        return random.randint(1, 8)

    def d10(self) -> int:
        return random.randint(1, 10)

    def d12(self) -> int:
        return random.randint(1, 12)

    def d20(self) -> int:
        return random.randint(1, 20)

    def d100(self) -> int:
        return random.randint(1, 100)

    def random(self) -> float:
        return random.random()


class GameContext:
    """
    Root context object exposed to scripts as `tw` (and `game`).
    """

    def __init__(
        self,
        avatar_data: Optional[dict[str, Any]] = None,
        current_scene_id: str = "",
        entities: Optional[dict[str, dict[str, Any]]] = None,
        exit_states: Optional[dict[str, Any]] = None,
        quests: Optional[list[dict[str, Any]]] = None,
        script_vars: Optional[dict[str, Any]] = None,
        in_game_time: int = 0,
        story_flags: Optional[dict[str, Any]] = None,
        variables: Optional[dict[str, Any]] = None,
        is_debug_enabled: bool = False,
        llm_asker: Optional[LlmAsker] = None,
        image_generator: Optional[ImageGenerator] = None,
        clock: Optional[dict[str, Any]] = None,
        active_sequence_id: Optional[str] = None,
        sequences: Optional[list[dict[str, Any]]] = None,
        sequence_progression_mode: str = "linear",
        audio: Optional[dict[str, Any]] = None,
        audio_library: Optional[list[dict[str, Any]]] = None,
        party: Optional[dict[str, Any]] = None,
        respawn: Optional[dict[str, Any]] = None,
        npc_memory: Optional[dict[str, Any]] = None,
        attitudes: Optional[dict[str, Any]] = None,
        conversations: Optional[dict[str, Any]] = None,
        routines: Optional[dict[str, Any]] = None,
        npc_pool: Optional[dict[str, Any]] = None,
        travel: Optional[dict[str, Any]] = None,
        checks: Optional[dict[str, Any]] = None,
        player_message: str = "",
        language: Optional[str] = None,
        status_catalog: Optional[dict[str, dict[str, Any]]] = None,
    ):
        raw_vars = dict(script_vars if script_vars is not None else (variables or {}))
        self.is_debug_enabled = bool(is_debug_enabled)
        self.changeset = ScriptChangeset()
        self.turn = self.player_turn = TurnProxy(player_message=player_message, language=language)
        self.player = PlayerProxy(
            avatar_data or {},
            self.changeset,
            status_catalog=status_catalog,
            elapsed_ticks=in_game_time,
        )
        self.inventory = InventoryProxy(self.player)
        entity_dict = entities or {}
        npc_entities = {
            k: v
            for k, v in entity_dict.items()
            if str(v.get("entity_type") or "").upper() == "NPC"
            or v.get("npc_type")
            or v.get("is_npc")
        }
        object_entities = {k: v for k, v in entity_dict.items() if k not in npc_entities}
        self.npcs = NPCManagerProxy(
            npc_entities,
            self.changeset,
            NPCProxy,
            current_player_scene_id=current_scene_id,
            item_entities=object_entities,
        )
        self.npcs._status_catalog = status_catalog or {}  # type: ignore[attr-defined]
        self.npcs._elapsed_ticks = int(in_game_time or 0)  # type: ignore[attr-defined]
        self.objects = ObjectManagerProxy(
            object_entities,
            self.changeset,
            ObjectProxy,
            current_player_scene_id=current_scene_id,
        )
        self.items = self.objects
        self.npcs.load_memories(npc_memory)
        self.npcs.load_attitudes(attitudes, self.player)
        self.npcs.load_conversations(conversations)
        self.npcs.load_time_records(routines, npc_pool, self)
        mover = ItemMover(self.changeset, self.player, self.npcs, self.objects, current_scene_id)
        self.player._mover = self.npcs.mover = self.objects.mover = mover
        self.switches = SwitchesProxy(entity_dict, self.changeset, context=self)
        self.scene = SceneProxy(current_scene_id, self.changeset, self.npcs, self.objects)
        self.generated_scene: Optional[dict[str, Any]] = None
        self.exits = ExitProxy(exit_states or {}, self.changeset)
        self.vars = VarsProxy(raw_vars, self.changeset, story_flags=story_flags)
        self.flags = StoryFlagsProxy(story_flags or {}, self.changeset)
        # Without a generator (guards, hard rules, session init) tw.image.generate returns "".
        self.image = ImageProxy(
            image_generator, self.changeset, is_debug_enabled=self.is_debug_enabled
        )
        self.media = self.image
        self.story = StoryProxy(
            self.changeset, is_debug_enabled=self.is_debug_enabled, image=self.image
        )
        self.log = LogProxy(self.changeset, is_debug_enabled=self.is_debug_enabled)
        self.console = self.log
        self.npcs.debug = lambda message: self.log.debug(message, in_game=True)
        self.memories = MemoriesProxy(self.changeset)
        # tw.time: the clock view comes from game_clock.clock_view(); without one, defaults.
        self.time = TimeProxy(self.changeset, clock or default_clock_view(in_game_time), self)
        self.game = GameProxy(
            self.changeset, in_game_time, clock=self.time, respawn=respawn, travel=travel
        )
        self.session = self.game
        self.quests = QuestsProxy(quests or [], self.changeset)
        self.awards = AwardsProxy(self.changeset)
        self.sequences = SequencesProxy(
            self.changeset,
            active_sequence_id=active_sequence_id,
            sequences=sequences,
            vars_proxy=self.vars,
            progression_mode=sequence_progression_mode,
        )
        self.sequence = self.sequences
        self.dice = DiceProxy()
        # tw.checks: visible d20 checks (check_proxy.checks_view); without a view, base attributes.
        self.checks = ChecksProxy(self.changeset, checks, self.player.get_stat, self)
        self.dialog = DialogProxy(self.changeset, self)
        # tw.cutscene: queues a cut-scene of the adventure's library (cutscenes/proxy.py).
        self.cutscene = CutsceneProxy(self.changeset, debug=self.debug)
        self.cutscenes = self.cutscene
        # tw.audio: the session's audio state (audio_state.read_audio_state), else empty.
        self.audio = AudioProxy(self.changeset, audio, self, library=audio_library)
        # Former name, kept so scripts written before the rename keep working.
        self.music = self.audio
        # tw.party: the session party (entity_states["__party__"]), else empty.
        self.party = PartyProxy(self.changeset, party, npc_entities, self.npcs, self)
        # Without an asker (guards, hard rules, session init) tw.llm.ask returns "".
        self.llm = LlmProxy(llm_asker, self.changeset, is_debug_enabled=self.is_debug_enabled)
        self.json = JsonProxy(self.changeset, is_debug_enabled=self.is_debug_enabled)

    def switch(self, switch_id_or_name: str) -> SwitchProxy:
        """Shortcut for tw.switches.get(switch_id_or_name)."""
        return self.switches.get(switch_id_or_name)

    def narrate(self, message: str) -> None:
        """Shortcut for tw.story.narrate(). Emits GM narration."""
        self.story.narrate(message)

    def narrate_raw(self, message: str) -> None:
        """Shortcut for tw.story.narrate_raw(). Emits verbatim GM narration."""
        self.story.narrate_raw(message)

    def show_message(self, message: str) -> None:
        """Deprecated alias for tw.story.narrate(), kept for existing adventures."""
        self.story.narrate(message)

    def system(self, message: str) -> None:
        """Shortcut for tw.story.system_message(). Emits system notification."""
        self.story.system_message(message)

    def generate_image(
        self,
        prompt: str,
        model: str = "simple",
        apply_style: bool = True,
        show_in_chat: bool = True,
        caption: str = "",
    ) -> str:
        """Shortcut for tw.image.generate(). Returns the image URL or ""."""
        return self.image.generate(prompt, model, apply_style, show_in_chat, caption)

    def show_image(self, image_url: str, caption: str = "") -> None:
        """Shortcut for tw.image.show(). Posts an image to the story feed."""
        self.image.show(image_url, caption)

    def save(self, label: str = "") -> None:
        """Creates a save state (checkpoint) of the game, e.g. before an important decision."""
        if len(self.changeset.save_requests) < MAX_SAVES_PER_SCRIPT:
            self.changeset.save_requests.append(str(label or "").strip())

    def direct(self, instruction: str, after: Any = None, after_args: Any = None) -> None:
        """Shortcut for tw.story.direct(). Gives the GM a soft direction."""
        self.story.direct(instruction, after=after, after_args=after_args)

    def skip_narration(self) -> None:
        """Shortcut for tw.story.skip_narration(): no GM narration in the next pass."""
        self.story.skip_narration()

    def debug(self, *args: Any, sep: str = " ") -> None:
        """Emits an in-game debug notification if debug mode is active and logs to console."""
        self.log.debug(*args, sep=sep, in_game=True)

    def debug_message(self, *args: Any, sep: str = " ") -> None:
        """Alias for tw.debug()."""
        self.debug(*args, sep=sep)

    @property
    def player_message(self) -> str:
        """Shortcut for tw.turn.player_message: the player's message in the current turn."""
        return self.turn.player_message
