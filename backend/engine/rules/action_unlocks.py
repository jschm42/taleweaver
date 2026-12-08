"""Unlock rules of the protagonist's special attacks and talents (rule shape and announcement)."""

from __future__ import annotations

from typing import Any

# Special action field -> hard rule key understood by HardRuleEvaluator.
UNLOCK_RULE_FIELDS = {
    "unlock_required_item_id": "required_item_id",
    "unlock_required_scene_id": "required_scene_id",
    "unlock_required_defeated_npc_id": "required_defeated_npc_id",
    "unlock_guard_expression": "guard_expression",
}


def unlock_rule(action: dict[str, Any]) -> dict[str, Any]:
    """The hard rule dict of a special action or talent."""
    return {rule_key: action.get(field) for field, rule_key in UNLOCK_RULE_FIELDS.items()}


def unlock_message(action: dict[str, Any], label: str = "Special attack") -> str:
    """The chat announcement for a newly unlocked special action or talent."""
    msg = f"✨ {label} unlocked: {action.get('name') or action.get('id')}!"
    text = str(action.get("unlock_text") or "").strip()
    return f"{msg} {text}" if text else msg
