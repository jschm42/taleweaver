"""Changes between two JSON states and how to take them back.

A change names the place (``path``) and the value before and after. A path segment is a dict key
or ``{"id": X}`` for a list item with that id, so taking back a change of one chapter leaves the
other chapters alone. ``before`` is missing when the value was added, ``after`` when it was removed.
"""

from copy import deepcopy
from typing import Any, Optional

Change = dict[str, Any]
_ABSENT = object()


class RevertConflictError(Exception):
    """A value changed again after the recorded change; ``path`` says where."""

    def __init__(self, path: list[Any]) -> None:
        super().__init__(path_text(path))
        self.path = path


def path_text(path: list[Any]) -> str:
    return " / ".join(str(p["id"]) if isinstance(p, dict) else str(p) for p in path)


def _by_id(value: Any) -> Optional[dict[str, Any]]:
    """List items keyed by their unique ``id``; None for any other list."""
    if not isinstance(value, list) or not all(isinstance(v, dict) and v.get("id") for v in value):
        return None
    items = {str(v["id"]): v for v in value}
    return items if len(items) == len(value) else None


def _change(path: list[Any], before: Any, after: Any, index: Optional[int] = None) -> Change:
    change: Change = {"path": path}
    if before is not _ABSENT:
        change["before"] = deepcopy(before)
    if after is not _ABSENT:
        change["after"] = deepcopy(after)
    if index is not None:
        change["index"] = index
    return change


def _dict_changes(before: dict, after: dict, path: list[Any]) -> list[Change]:
    changes: list[Change] = []
    for key in [*before, *(k for k in after if k not in before)]:
        old, new = before.get(key, _ABSENT), after.get(key, _ABSENT)
        changes += _value_changes(old, new, [*path, key])
    return changes


def _list_changes(before: list, after: list, path: list[Any]) -> list[Change]:
    old_items, new_items = _by_id(before), _by_id(after)
    if old_items is None or new_items is None:
        return [_change(path, before, after)]
    kept_before = [i for i in old_items if i in new_items]
    kept_after = [i for i in new_items if i in old_items]
    if kept_before != kept_after:
        return [_change(path, before, after)]
    changes: list[Change] = []
    for position, (item_id, old) in enumerate(old_items.items()):
        place = [*path, {"id": item_id}]
        if item_id in new_items:
            changes += _value_changes(old, new_items[item_id], place)
        else:
            changes.append(_change(place, old, _ABSENT, index=position))
    added = [i for i in new_items if i not in old_items]
    return changes + [_change([*path, {"id": i}], _ABSENT, new_items[i]) for i in added]


def _value_changes(before: Any, after: Any, path: list[Any]) -> list[Change]:
    if before == after:
        return []
    if isinstance(before, dict) and isinstance(after, dict):
        return _dict_changes(before, after, path)
    if isinstance(before, list) and isinstance(after, list):
        return _list_changes(before, after, path)
    return [_change(path, before, after)]


def json_changes(before: dict[str, Any], after: dict[str, Any]) -> list[Change]:
    """Every change that turns ``before`` into ``after``."""
    return _dict_changes(before, after, [])


def _child(container: Any, segment: Any) -> Any:
    if isinstance(segment, dict):
        return (_by_id(container) or {}).get(segment["id"], _ABSENT)
    return container.get(segment, _ABSENT) if isinstance(container, dict) else _ABSENT


def _put(container: Any, segment: Any, change: Change) -> None:
    if not isinstance(segment, dict):
        if "before" in change:
            container[segment] = deepcopy(change["before"])
        else:
            container.pop(segment, None)
        return
    position = next((i for i, v in enumerate(container) if str(v["id"]) == segment["id"]), None)
    if position is not None:
        container.pop(position)
    if "before" in change:
        place = position if position is not None else change.get("index", len(container))
        container.insert(place, deepcopy(change["before"]))


def revert_changes(state: dict[str, Any], changes: list[Change]) -> dict[str, Any]:
    """``state`` without the changes; ``RevertConflictError`` when one was changed again."""
    result = deepcopy(state)
    # Removed list items come back in their old order, so every index fits when it is used.
    for change in changes:
        *parents, last = change["path"]
        container: Any = result
        for segment in parents:
            container = _child(container, segment)
        if container is _ABSENT or _child(container, last) != change.get("after", _ABSENT):
            raise RevertConflictError(change["path"])
        _put(container, last, change)
    return result
