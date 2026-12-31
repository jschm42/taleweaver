"""What a check reads from the hero: effective attributes and helpful things."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from backend.engine.checks.core import BONUS_STEP, CheckBonus
from backend.engine.rules.stat_aggregator import calculate_total_stats
from backend.engine.rules.status_effect_runtime import get_status_catalog
from backend.engine.rules.talents import normalize_talents


def hero_attributes(adventure: Any, state: Any, avatar: Any) -> dict[str, Any]:
    """The hero's effective attributes: equipment and status effects included."""
    catalog = get_status_catalog(adventure, state.entity_states)
    return calculate_total_stats(avatar, status_catalog=catalog)


def _matching_name(entries: Iterable[Any], wanted: str) -> str:
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        name = str(entry.get("name") or entry.get("id") or "")
        if wanted in {str(entry.get("id") or "").strip().upper(), name.strip().upper()}:
            return name
    return ""


def help_bonus(avatar: Any, help_id: str | None) -> tuple[CheckBonus, ...]:
    """+2 for a carried item or an unlocked talent; anything else the model names is ignored."""
    wanted = str(help_id or "").strip().upper()
    if not wanted:
        return ()
    stats = avatar.stats if isinstance(avatar.stats, dict) else {}
    unlocked = set(stats.get("unlocked_talents") or [])
    talents = [t for t in normalize_talents(stats.get("talents")) if t["id"] in unlocked]
    name = _matching_name(avatar.inventory or [], wanted) or _matching_name(talents, wanted)
    return (CheckBonus(name, BONUS_STEP),) if name else ()
