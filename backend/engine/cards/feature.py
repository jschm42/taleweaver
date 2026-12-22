"""The admin switch of the experimental Talewyrd feature."""

from __future__ import annotations

from typing import Any, Optional


def is_talewyrd_enabled(game_settings: Optional[dict[str, Any]]) -> bool:
    return bool((game_settings or {}).get("talewyrd_enabled", True))
