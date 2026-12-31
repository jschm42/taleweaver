"""Item tag inspection and lookup mixins for ``ObjectProxy`` and ``tw.objects`` / ``tw.items``."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from backend.engine.rules.item_tags import has_item_tag, item_tags_of, normalize_item_tag
from backend.engine.scripting.item_ops import DESTROYED_SCENE_ID

if TYPE_CHECKING:
    from backend.engine.scripting.context import ObjectProxy


class ItemTagsMixin:
    """Mixed into ``ObjectProxy``; exposes ``.tags`` and ``.has_tag(tag)``."""

    _data: dict[str, Any]

    @property
    def tags(self) -> list[str]:
        """Normalized lower-case tags on this item (copy)."""
        return list(item_tags_of(self._data))

    def has_tag(self, tag: str) -> bool:
        """True when this item carries ``tag`` (case- and space-normalized)."""
        return has_item_tag(self._data, tag)


class ItemTagLookupMixin:
    """Mixed into ``ObjectManagerProxy`` (``tw.objects`` / ``tw.items``)."""

    _entities: dict[str, dict[str, Any]]

    if TYPE_CHECKING:

        def get(self, entity_id: str) -> ObjectProxy: ...

    def by_tag(self, tag: str) -> list[ObjectProxy]:
        """Returns proxies for all non-destroyed world items carrying ``tag``."""
        wanted = normalize_item_tag(tag)
        if not wanted:
            return []
        found: list[ObjectProxy] = []
        for eid, data in self._entities.items():
            if data.get("current_scene_id") == DESTROYED_SCENE_ID:
                continue
            if has_item_tag(data, wanted):
                proxy = self.get(eid)
                if getattr(proxy, "is_destroyed", False):
                    continue
                found.append(proxy)
        return found

    def with_tag(self, tag: str) -> list[ObjectProxy]:
        """Alias for ``by_tag(tag)``."""
        return self.by_tag(tag)
