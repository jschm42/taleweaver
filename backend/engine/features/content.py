"""Which feature modules have content in an adventure (the input of ``auto``)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from backend.engine.features.catalog import FEATURE_MODULES, FeatureContent


def content_flags(
    adventure: Mapping[str, Any],
    scenes: Iterable[Mapping[str, Any]],
    npcs: Iterable[Mapping[str, Any]],
) -> dict[str, bool]:
    """``{feature_id: has content}`` for every catalog module."""
    content = FeatureContent(adventure=adventure, scenes=list(scenes), npcs=list(npcs))
    return {module.id: module.has_content(content) for module in FEATURE_MODULES}
