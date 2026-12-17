"""UI projection and GM prompt formatting for active runtime status effects."""

from __future__ import annotations

from typing import Any, Optional

from backend.engine.rules.status_effect_runtime import (
    CATEGORY_BADGE_COLORS,
    LEGACY_STATUS_MODIFIERS,
    effective_status_interval,
    normalize_active_entry,
    status_effect_script_scope,
)
from backend.engine.time.adapter import format_duration_ticks


def enrich_status_effects_for_ui(
    status_list: Any,
    catalog: Optional[dict[str, dict[str, Any]]] = None,
    elapsed_ticks: int = 0,
    *,
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """Projects active status effects into UI-ready structured dictionaries."""
    if not isinstance(status_list, list):
        return []
    resolved = catalog or {}
    out: list[dict[str, Any]] = []
    for row in status_list:
        entry = normalize_active_entry(row, elapsed_ticks, resolved)
        if entry is None:
            continue
        eid = entry["effect_id"]
        defn = resolved.get(eid)
        category = str(defn.get("category") or "debuff") if defn else "ad_hoc"
        stacks = int(entry.get("stacks", 1) or 1)
        scope = status_effect_script_scope(entry, resolved, elapsed_ticks)
        rem = scope["remaining_ticks"]
        next_in = scope["next_tick_in"]
        iv = effective_status_interval(entry, defn)
        raw_mods = defn.get("stat_modifiers") if defn else None
        if not raw_mods and isinstance(row, str):
            raw_mods = LEGACY_STATUS_MODIFIERS.get(row)
        scaled_mods = (
            {k: int(v) * stacks for k, v in raw_mods.items() if isinstance(v, int)}
            if isinstance(raw_mods, dict)
            else {}
        )
        out.append(
            {
                **scope,
                "description": str(defn.get("description") or "") if defn else "",
                "icon": str(defn.get("icon") or "") if defn else "",
                "color": (
                    str(defn.get("color") or "")
                    if defn and defn.get("color")
                    else CATEGORY_BADGE_COLORS.get(category, "#64748b")
                ),
                "tick_interval_ticks": iv,
                "tick_interval_label": (
                    format_duration_ticks(iv, time_system=time_system, time_config=time_config)
                    if isinstance(iv, int) and scope["tick_mode"] != "turns"
                    else (f"{iv} turn(s)" if isinstance(iv, int) else None)
                ),
                "remaining_label": (
                    format_duration_ticks(rem, time_system=time_system, time_config=time_config)
                    if isinstance(rem, int)
                    else None
                ),
                "next_tick_label": (
                    format_duration_ticks(next_in, time_system=time_system, time_config=time_config)
                    if isinstance(next_in, int)
                    else None
                ),
                "stat_modifiers": scaled_mods,
                "gm_narration_hint": str(defn.get("gm_narration_hint") or "") if defn else "",
                "ad_hoc": bool(entry.get("ad_hoc", False)),
            }
        )
    return out


def status_effects_prompt_block(
    status_list: Any,
    catalog: Optional[dict[str, dict[str, Any]]] = None,
    elapsed_ticks: int = 0,
    *,
    time_system: str = "calendar",
    time_config: Optional[dict[str, Any]] = None,
) -> str:
    """Formats active status effects (with timing & GM narration hints) for Pass 1/Pass 2."""
    enriched = enrich_status_effects_for_ui(
        status_list,
        catalog,
        elapsed_ticks,
        time_system=time_system,
        time_config=time_config,
    )
    if not enriched:
        return ""
    lines: list[str] = ["ACTIVE STATUS EFFECTS:"]
    for item in enriched:
        parts = [f"- {item['name']} [{item['category']}]"]
        if item["stacks"] > 1:
            parts[0] += f" x{item['stacks']}"
        if item.get("remaining_label"):
            parts.append(f"Remaining: {item['remaining_label']}")
        if item.get("next_tick_label"):
            parts.append(f"Next tick in: {item['next_tick_label']}")
        if item.get("gm_narration_hint"):
            parts.append(f"Hint: {item['gm_narration_hint']}")
        lines.append(" | ".join(parts))
    return "\n".join(lines)
