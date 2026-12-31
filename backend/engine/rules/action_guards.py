"""Item action guards: deterministic conditions checked before an item action runs.

Each item (except ``CONSTRUCTABLE`` recipes) may declare optional guards in
``metadata_json["action_guards"]`` keyed by action name (``equip``, ``unequip``, ``use``,
``pickup``, ``drop``, ``transfer``). Every guard holds ``{"expression": str, "fail_message": str}``.

Expressions are evaluated through the same sandboxed interpreter as switch gates. When a guard
raises a runtime or sandbox error, it **fails open** with a warning log so a broken script can
never soft-lock an item on the player.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

ACTION_GUARDS_KEY = "action_guards"
ACTION_GUARD_ACTIONS: tuple[str, ...] = ("equip", "unequip", "use", "pickup", "drop", "transfer")
ACTION_GUARD_ALIASES: dict[str, str] = {
    "consume": "use",
    "pick_up": "pickup",
    "take": "pickup",
    "give": "transfer",
}
EXPRESSION_MAX_LEN = 500
FAIL_MESSAGE_MAX_LEN = 300

_DEFAULT_FAIL_MESSAGES: dict[str, str] = {
    "equip": "{name} cannot be equipped right now.",
    "unequip": "{name} cannot be unequipped right now.",
    "use": "{name} cannot be used right now.",
    "pickup": "{name} cannot be picked up right now.",
    "drop": "{name} cannot be dropped right now.",
    "transfer": "{name} cannot be given away or stored right now.",
}


def normalize_action_name(raw: Any) -> str | None:
    """Maps an action token or alias to one of ``ACTION_GUARD_ACTIONS``, else ``None``."""
    cleaned = str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    mapped = ACTION_GUARD_ALIASES.get(cleaned, cleaned)
    return mapped if mapped in ACTION_GUARD_ACTIONS else None


def _clean_guard_entry(entry: Any) -> dict[str, str] | None:
    if isinstance(entry, str):
        expr = entry.strip()[:EXPRESSION_MAX_LEN]
        return {"expression": expr, "fail_message": ""} if expr else None
    if not isinstance(entry, dict):
        return None
    expr = str(entry.get("expression") or "").strip()[:EXPRESSION_MAX_LEN]
    if not expr:
        return None
    fail_message = str(entry.get("fail_message") or "").strip()[:FAIL_MESSAGE_MAX_LEN]
    return {"expression": expr, "fail_message": fail_message}


def _iter_raw_guards(raw: Any) -> list[tuple[Any, Any]]:
    if isinstance(raw, dict):
        return list(raw.items())
    if isinstance(raw, list):
        return [(entry.get("action"), entry) for entry in raw if isinstance(entry, dict)]
    return []


def normalize_action_guards(raw: Any) -> dict[str, dict[str, str]]:
    """Normalizes a dict or list of action guards into ``{action: {expression, fail_message}}``."""
    collected: dict[str, dict[str, str]] = {}
    for raw_action, raw_entry in _iter_raw_guards(raw):
        action = normalize_action_name(raw_action)
        cleaned = _clean_guard_entry(raw_entry) if action else None
        if action and cleaned:
            collected[action] = cleaned
    return {action: collected[action] for action in ACTION_GUARD_ACTIONS if action in collected}


def action_guards_of(entity_or_meta: Any) -> dict[str, dict[str, str]]:
    """Returns normalized action guards from an entity row, item dict, or metadata dict."""
    if not entity_or_meta:
        return {}
    is_dict = isinstance(entity_or_meta, dict)
    item_type = str(
        (entity_or_meta.get("item_type") if is_dict else getattr(entity_or_meta, "item_type", ""))
        or ""
    ).upper()
    if item_type == "CONSTRUCTABLE":
        return {}
    raw_top = entity_or_meta.get(ACTION_GUARDS_KEY) if is_dict else None
    if raw_top:
        return normalize_action_guards(raw_top)
    metadata = (
        entity_or_meta.get("metadata_json")
        if is_dict
        else getattr(entity_or_meta, "metadata_json", None)
    )
    if isinstance(metadata, dict) and metadata.get(ACTION_GUARDS_KEY):
        return normalize_action_guards(metadata.get(ACTION_GUARDS_KEY))
    if is_dict and any(
        key in ACTION_GUARD_ACTIONS or key in ACTION_GUARD_ALIASES for key in entity_or_meta
    ):
        return normalize_action_guards(entity_or_meta)
    return {}


def has_action_guards(entity_or_meta: Any) -> bool:
    """True when the entity or metadata defines at least one valid action guard."""
    return bool(action_guards_of(entity_or_meta))


def guard_syntax_errors(guards: dict[str, dict[str, str]]) -> list[tuple[str, str]]:
    """Returns ``[(action, first_error), ...]`` for any syntactically invalid guard expression."""
    # Lazy import keeps features.catalog free of scripting/attitudes import cycles.
    from backend.engine.scripting.sandbox import SafeAstInterpreter

    errors: list[tuple[str, str]] = []
    for action, entry in guards.items():
        expr = entry.get("expression", "")
        if not expr:
            continue
        found = SafeAstInterpreter.check_expression_syntax(expr)
        if found:
            errors.append((action, found[0]))
    return errors


def _item_label(item: Any, item_name: str) -> str:
    if item_name:
        return item_name
    if isinstance(item, dict):
        return str(item.get("name") or item.get("id") or "This item")
    return str(getattr(item, "name", None) or getattr(item, "id", None) or "This item")


def evaluate_action_guard(
    item: Any,
    action: str,
    context: Any,
    *,
    item_name: str = "",
) -> tuple[bool, str | None]:
    """Checks ``action`` guard on ``item``; returns ``(allowed, refusal_message)``.

    Missing guards allow the action. Evaluation errors **fail open** with a warning log.
    """
    normalized = normalize_action_name(action)
    if not normalized:
        return True, None
    guard = action_guards_of(item).get(normalized)
    if not guard:
        return True, None
    # Lazy import keeps features.catalog free of scripting/attitudes import cycles.
    from backend.engine.scripting.sandbox import (
        SafeAstInterpreter,
        ScriptExecutionError,
        ScriptSecurityError,
        ScriptTimeoutError,
    )

    label = _item_label(item, item_name)
    code = guard["expression"]
    try:
        result = SafeAstInterpreter().evaluate_expression(code, {"tw": context, "game": context})
    except (ScriptSecurityError, ScriptTimeoutError, ScriptExecutionError, Exception) as exc:
        logger.warning(
            "[ActionGuard] Guard '%s' on '%s' failed with error (allowing action): %s",
            normalized,
            label,
            exc,
        )
        return True, None
    if bool(result):
        return True, None
    default_msg = _DEFAULT_FAIL_MESSAGES[normalized].format(name=label)
    return False, guard["fail_message"] or default_msg
