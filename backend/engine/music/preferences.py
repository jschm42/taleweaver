"""The player's music preferences in ``User.game_settings["player_music"]``.

Shape: ``{"mode": "fill", "profile_id": "<id>" | None, "playlist_id": "<id>" | None}``. The
active music is either a profile (a playlist per game situation) or one playlist for every
situation; at most one of the two ids is set. The key is player-owned
(``USER_SCOPED_GAME_SETTING_KEYS``), so it never lands in the shared server settings.
"""

from __future__ import annotations

from typing import Any, Optional

from backend.core.tts_preferences import PLAYER_MUSIC_KEY
from backend.engine.music.catalog import DEFAULT_MODE, normalize_mode

__all__ = ["PLAYER_MUSIC_KEY", "read_music_preferences", "with_music_preferences"]


def _id(raw: Any) -> Optional[str]:
    return str(raw) if raw else None


def read_music_preferences(game_settings: Optional[dict[str, Any]]) -> dict[str, Any]:
    raw = (game_settings or {}).get(PLAYER_MUSIC_KEY)
    stored = raw if isinstance(raw, dict) else {}
    profile_id = _id(stored.get("profile_id"))
    return {
        "mode": normalize_mode(stored.get("mode", DEFAULT_MODE)),
        "profile_id": profile_id,
        "playlist_id": None if profile_id else _id(stored.get("playlist_id")),
    }


def with_music_preferences(
    game_settings: Optional[dict[str, Any]],
    mode: Any,
    profile_id: Optional[str],
    playlist_id: Optional[str] = None,
) -> dict[str, Any]:
    """A copy of ``game_settings`` with the music preferences replaced (a profile wins)."""
    return {
        **(game_settings or {}),
        PLAYER_MUSIC_KEY: {
            "mode": normalize_mode(mode),
            "profile_id": profile_id or None,
            "playlist_id": None if profile_id else (playlist_id or None),
        },
    }
