"""Read-only hero profile on ``tw.player``: who the chosen hero is.

Scripts branch on the hero's tags, attributes and talents instead of a character id, so they
work for every hero an adventure offers. Values come from the avatar data the context builders
fill with ``engine.characters.hero_profile.script_avatar_data``.
"""

from __future__ import annotations

from typing import Any

from backend.engine.characters.sheet import ATTRIBUTES


class PlayerProfileMixin:
    """Mixed into ``PlayerProxy``; needs ``self._avatar`` and ``self.get_stat``."""

    _avatar: dict[str, Any]

    def get_stat(self, stat_name: str, default: Any = 0) -> Any:
        """Provided by ``PlayerProxy``."""
        raise NotImplementedError

    def _text(self, key: str) -> str:
        return str(self._avatar.get(key) or "")

    @property
    def role(self) -> str:
        return self._text("role")

    @property
    def description(self) -> str:
        return self._text("description")

    @property
    def goal(self) -> str:
        return self._text("goal")

    @property
    def personality(self) -> str:
        return self._text("character")

    @property
    def appearance(self) -> str:
        return self._text("appearance")

    @property
    def tags(self) -> list[str]:
        return [str(tag) for tag in (self._avatar.get("tags") or [])]

    def has_tag(self, tag: str) -> bool:
        """True when the hero carries ``tag`` (case-insensitive)."""
        wanted = str(tag or "").strip().lower()
        return bool(wanted) and wanted in (t.lower() for t in self.tags)

    @property
    def attributes(self) -> dict[str, Any]:
        """The six attributes, including ``set_stat`` changes made earlier in the same script."""
        return {key: self.get_stat(key, 10) for key in ATTRIBUTES}

    @property
    def max_hp(self) -> int:
        return int(self._avatar.get("max_hp") or 0)

    @property
    def max_mana(self) -> int:
        return int(self._avatar.get("max_mana") or 0)

    @property
    def max_stamina(self) -> int:
        return int(self._avatar.get("max_stamina") or 0)

    @property
    def talents(self) -> list[dict[str, str]]:
        return [dict(talent) for talent in (self._avatar.get("talents") or [])]

    def has_talent(self, talent: str) -> bool:
        """True when the hero can use the talent with this id or name (case-insensitive)."""
        wanted = str(talent or "").strip().lower()
        return bool(wanted) and any(
            wanted in (str(t.get("id", "")).lower(), str(t.get("name", "")).lower())
            for t in self.talents
        )
