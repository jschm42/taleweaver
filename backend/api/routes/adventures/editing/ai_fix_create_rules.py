"""Which elements an assistant proposal may create, and whether a creation can be applied."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from backend.api.routes.adventures.editing.common import EDITOR_ID_PATTERN, OBJECT_ID_PATTERN

# Create patch type -> the patch type whose length limits apply. The order is the order of
# application: later kinds may refer to earlier ones.
CREATE_TARGET_TYPES: dict[str, str] = {
    "new_scene": "scene",
    "new_object": "object",
    "new_npc": "npc",
    "new_exit": "exit",
    "new_quest": "quest",
}
_APPLY_ORDER = {kind: position for position, kind in enumerate(CREATE_TARGET_TYPES)}

# Item types that need no structured configuration (switch states, recipes) to work.
CREATABLE_ITEM_TYPES = frozenset(
    {"DEFAULT", "CONSUMABLE", "READABLE", "WEARABLE", "WEAPON", "CONTAINER", "TIME_SKIP"}
)
ROUTE_SEPARATOR = "->"
_EXIT_LABEL_MAX = 100
_EXIT_TYPES = frozenset({"bidirectional", "one_way"})
_LOCK_FIELDS = ("code_to_unlock", "item_to_unlock", "rule_to_unlock")
_RESERVED_SCENE_PREFIX = "DYN_"

_ENTITY_FIELDS = frozenset({"name", "description", "current_scene_id", "appearance", "is_hidden"})
# Hidden NPCs are revealed by a guard (set with a regular "npc" patch), not by a reveal rule.
_CREATE_FIELDS: dict[str, frozenset[str]] = {
    "new_npc": _ENTITY_FIELDS | {"goal", "character", "is_killable", "hp"},
    "new_object": _ENTITY_FIELDS | {"item_type", "is_portable", "reveal_rule"},
    "new_scene": frozenset({"label", "description", "decorative_objects", "section_id"}),
    "new_exit": frozenset(
        {
            "label",
            "exit_type",
            "lock_description",
            *_LOCK_FIELDS,
            "travel_minutes",
            "travel_label",
        }
    ),
    "new_quest": frozenset(
        {
            "title",
            "description",
            "goal",
            "impact",
            "exp_reward",
            "is_main",
            "required_item_id",
            "required_scene_id",
            "required_defeated_npc_id",
            "guard_expression",
            "sequence_id",
            "section_id",
        }
    ),
}
_REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "new_npc": ("name", "description", "current_scene_id"),
    "new_object": ("name", "description", "current_scene_id"),
    "new_scene": ("label", "description"),
    "new_exit": ("label",),
    "new_quest": ("title", "description", "goal"),
}


def is_create_type(target_type: str) -> bool:
    return target_type in CREATE_TARGET_TYPES


def limits_type(target_type: str) -> str:
    """The update patch type whose field length limits apply to ``target_type``."""
    return CREATE_TARGET_TYPES.get(target_type, target_type)


def apply_position(target_type: str) -> int:
    """Creations come first, then the changes of existing elements that may refer to them."""
    return _APPLY_ORDER.get(target_type, len(_APPLY_ORDER))


def is_allowed_create_field(target_type: str, field_name: str) -> bool:
    return field_name in _CREATE_FIELDS.get(target_type, frozenset())


def upper_id(value: Any) -> str:
    return str(value or "").strip().upper()


def route_ends(route: str) -> tuple[str, str]:
    """The two scene ids of ``FROM->TO`` (empty strings when it is not a route)."""
    left, separator, right = route.partition(ROUTE_SEPARATOR)
    return (upper_id(left), upper_id(right)) if separator else ("", "")


def _ids(rows: Iterable[dict[str, Any]] | None) -> set[str]:
    return {upper_id(row.get("id")) for row in rows or []}


def _routes(ends: tuple[str, str], exit_type: Any) -> set[tuple[str, str]]:
    return {ends, ends[::-1]} if str(exit_type) == "bidirectional" else {ends}


@dataclass
class KnownWorld:
    """The ids a proposal may refer to; creations of the proposal are added on the way."""

    scene_regions: dict[str, Any]
    npcs: set[str]
    objects: set[str]
    quests: set[str]
    sequences: set[str]
    built_regions: set[str]
    routes: set[tuple[str, str]] = field(default_factory=set)

    @classmethod
    def of(cls, summary: dict[str, Any]) -> "KnownWorld":
        world = cls(
            scene_regions={
                upper_id(s.get("id")): s.get("section_id") for s in summary.get("scenes") or []
            },
            npcs=_ids(summary.get("npcs")),
            objects=_ids(summary.get("objects")),
            quests=_ids(summary.get("quests")),
            sequences=_ids(summary.get("sequences")),
            built_regions=_ids(
                s for s in summary.get("sections") or [] if s.get("status") != "stub"
            ),
        )
        for row in summary.get("exits") or []:
            ends = (upper_id(row.get("from_scene_id")), upper_id(row.get("to_scene_id")))
            world.routes |= _routes(ends, row.get("exit_type"))
        return world

    def add(self, target_type: str, target_id: str, updates: dict[str, Any]) -> None:
        if target_type == "new_scene":
            self.scene_regions[target_id] = updates.get("section_id")
        elif target_type == "new_exit":
            self.routes |= _routes(route_ends(target_id), updates.get("exit_type"))
        else:
            {"new_npc": self.npcs, "new_object": self.objects, "new_quest": self.quests}[
                target_type
            ].add(target_id)


def _exit_problems(target_id: str, updates: dict[str, Any], world: KnownWorld) -> list[str]:
    start, end = route_ends(target_id)
    if not start or not end or start == end:
        return [f"new_exit id '{target_id}' (use FROM_SCENE_ID->TO_SCENE_ID)"]
    problems = [
        f"new_exit scene '{scene}' does not exist"
        for scene in (start, end)
        if scene not in world.scene_regions
    ]
    if (start, end) in world.routes:
        problems.append(f"an exit from {start} to {end} already exists")
    if len(str(updates.get("label") or "").strip()) > _EXIT_LABEL_MAX:
        problems.append(f"new_exit.label is too long (max {_EXIT_LABEL_MAX})")
    if updates.get("exit_type") not in _EXIT_TYPES:
        problems.append(f"new_exit.exit_type {updates.get('exit_type')}")
    is_locked = any(updates.get(name) for name in _LOCK_FIELDS)
    if is_locked and not str(updates.get("lock_description") or "").strip():
        problems.append("new_exit.lock_description is missing")
    return problems


def _entity_problems(target_type: str, updates: dict[str, Any], world: KnownWorld) -> list[str]:
    problems = []
    scene_id = upper_id(updates.get("current_scene_id"))
    if scene_id and scene_id not in world.scene_regions:
        problems.append(f"{target_type} scene '{scene_id}' does not exist")
    item_type = upper_id(updates.get("item_type") or "DEFAULT")
    if target_type == "new_object" and item_type not in CREATABLE_ITEM_TYPES:
        problems.append(f"new_object.item_type {item_type} cannot be created")
    return problems


def _quest_problems(updates: dict[str, Any], world: KnownWorld) -> list[str]:
    known = {
        "required_item_id": world.objects,
        "required_scene_id": set(world.scene_regions),
        "required_defeated_npc_id": world.npcs,
        "sequence_id": world.sequences,
    }
    return [
        f"new_quest.{name} '{updates[name]}' does not exist"
        for name, ids in known.items()
        if updates.get(name) and upper_id(updates[name]) not in ids
    ]


def _id_problems(target_type: str, target_id: str, world: KnownWorld) -> list[str]:
    if target_type == "new_quest":
        pattern, taken = EDITOR_ID_PATTERN, world.quests
    else:
        pattern, taken = OBJECT_ID_PATTERN, {*world.scene_regions, *world.npcs, *world.objects}
    if not pattern.match(target_id):
        return [f"{target_type} id '{target_id}' (use A-Z, 0-9 and _, max 30 chars)"]
    if target_id in taken:
        return [f"{target_type} id '{target_id}' already exists"]
    if target_type == "new_scene" and target_id.startswith(_RESERVED_SCENE_PREFIX):
        return [f"scene ids starting with {_RESERVED_SCENE_PREFIX} are reserved"]
    return []


def creation_problems(
    target_type: str, target_id: str, updates: dict[str, Any], world: KnownWorld
) -> list[str]:
    """Reasons a create patch cannot be applied (empty when it is fine)."""
    problems = [] if target_type == "new_exit" else _id_problems(target_type, target_id, world)
    if problems:
        return problems
    problems += [
        f"{target_type}.{name} is missing"
        for name in _REQUIRED_FIELDS[target_type]
        if not str(updates.get(name) or "").strip()
    ]
    region = upper_id(updates.get("section_id"))
    if region and region not in world.built_regions:
        problems.append(f"{target_type} region '{region}' is planned or does not exist")
    if target_type == "new_exit":
        return problems + _exit_problems(target_id, updates, world)
    if target_type == "new_quest":
        return problems + _quest_problems(updates, world)
    if target_type == "new_scene":
        return problems
    return problems + _entity_problems(target_type, updates, world)
