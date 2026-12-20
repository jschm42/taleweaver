"""The editor's view of the feature switches: each module with its state and content."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.engine.features.catalog import FEATURE_MODULES
from backend.engine.features.content import template_content_flags
from backend.engine.features.settings import FEATURES_FIELD, feature_enabled, feature_state


async def feature_overview(db: AsyncSession, adventure: Any) -> dict[str, Any]:
    """Every module with its stored state (``auto``/``on``/``off``), its content and whether it applies."""
    flags = await template_content_flags(db, adventure)
    raw = getattr(adventure, FEATURES_FIELD, None)
    return {
        "modules": [
            {
                "id": module.id,
                "label": module.label,
                "description": module.description,
                "state": feature_state(raw, module.id),
                "has_content": flags[module.id],
                "enabled": feature_enabled(raw, module.id, flags[module.id]),
            }
            for module in FEATURE_MODULES
        ]
    }
