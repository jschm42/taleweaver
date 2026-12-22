"""The stored feature switches (``AdventureTemplate.features``).

Stored as ``{feature_id: "on" | "off"}``. ``auto`` is the default and is not stored: an
adventure without a stored value keeps the behaviour it had before the switches existed,
because a feature with content is ``auto``-on. Unknown ids and states are dropped.
"""

from __future__ import annotations

from typing import Any

from backend.engine.features.catalog import FEATURE_IDS, FEATURE_MODULES

AUTO = "auto"
ON = "on"
OFF = "off"
STATES = (AUTO, ON, OFF)
FEATURES_FIELD = "features"


def normalize_features(raw: Any) -> dict[str, str] | None:
    """Stored form: only the switches that differ from ``auto``; ``None`` when there are none."""
    if not isinstance(raw, dict):
        return None
    stored = {
        str(key): str(value).strip().lower()
        for key, value in raw.items()
        if str(key) in FEATURE_IDS and str(value).strip().lower() in (ON, OFF)
    }
    return stored or None


def feature_state(raw: Any, feature_id: str) -> str:
    """The stored switch of one feature; ``auto`` when nothing is stored."""
    stored = normalize_features(raw) or {}
    return stored.get(feature_id, AUTO)


def feature_enabled(raw: Any, feature_id: str, has_content: bool) -> bool:
    """Whether the feature applies: ``on``/``off`` win, ``auto`` follows the content."""
    state = feature_state(raw, feature_id)
    if state == ON:
        return True
    if state == OFF:
        return False
    return has_content


def disabled_features(raw: Any, content_flags: dict[str, bool]) -> frozenset[str]:
    """Ids of every catalog module that does not apply to this adventure."""
    return frozenset(
        module.id
        for module in FEATURE_MODULES
        if not feature_enabled(raw, module.id, bool(content_flags.get(module.id)))
    )


def disabled_pass1_fields(raw: Any, content_flags: dict[str, bool]) -> frozenset[str]:
    """Pass 1 fields of every module that does not apply to this adventure."""
    fields: set[str] = set()
    for module in FEATURE_MODULES:
        if not feature_enabled(raw, module.id, bool(content_flags.get(module.id))):
            fields |= module.pass1_fields
    return frozenset(fields)


def resolve_features(raw: Any, content_flags: dict[str, bool]) -> dict[str, bool]:
    """Every catalog feature with its resolved state; ``content_flags`` says what each has."""
    return {
        feature_id: feature_enabled(raw, feature_id, bool(content_flags.get(feature_id)))
        for feature_id in sorted(FEATURE_IDS)
    }
