"""The exit columns that make up an exit's content, shared by every place that copies exits.

Listing them once keeps a copy from silently dropping the unlock guard or scripts.
"""

from copy import deepcopy
from typing import Any

EXIT_SCRIPT_FIELDS = (
    "unlock_expression",
    "on_open_exit_script",
    "on_open_exit_text",
    "on_exit_used_script",
    "on_exit_used_text",
    "on_unlock_success_script",
    "on_unlock_success_text",
    "on_unlock_failure_script",
    "on_unlock_failure_text",
)
EXIT_CONTENT_FIELDS = (
    "from_scene_id",
    "to_scene_id",
    "label",
    "exit_type",
    "is_locked",
    "is_revealed",
    "companions_allowed",
    "travel_minutes",
    "travel_label",
    "access",
    "checks",
    "lock_description",
    "code_to_unlock",
    "item_to_unlock",
    "rule_to_unlock",
    "dynamic_zone",
    *EXIT_SCRIPT_FIELDS,
)


def exit_content(exit_row: Any) -> dict[str, Any]:
    """Content columns of a ``WorldExit`` row, as keyword arguments for a copy."""
    return {field: deepcopy(getattr(exit_row, field)) for field in EXIT_CONTENT_FIELDS}


def exit_scripts_from_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Unlock guard, scripts and texts from a serialized exit (manifest or session export)."""
    return {field: data.get(field) or None for field in EXIT_SCRIPT_FIELDS}
