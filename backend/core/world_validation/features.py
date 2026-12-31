"""Feature switches: warn when a feature is switched off but the adventure still has its content."""

from __future__ import annotations

from backend.core.world_validation.context import ValidationContext, finding
from backend.engine.features.catalog import FEATURE_MODULES, FeatureContent
from backend.engine.features.settings import FEATURES_FIELD, OFF, feature_state
from backend.schemas.validation import ValidationFinding


def check_feature_switches(ctx: ValidationContext) -> list[ValidationFinding]:
    """Content of a switched-off module is kept but never used; say so instead of hiding it."""
    content = FeatureContent(
        adventure=ctx.adventure,
        scenes=ctx.scenes,
        npcs=ctx.entities_of("NPC"),
        objects=ctx.entities_of("OBJECT"),
    )
    findings: list[ValidationFinding] = []
    for module in FEATURE_MODULES:
        if feature_state(ctx.adventure.get(FEATURES_FIELD), module.id) != OFF:
            continue
        if not module.has_content(content):
            continue
        findings.append(
            finding(
                "warn",
                "feature_off_has_content",
                f"'{module.label}' is switched off, but the adventure has content for it. "
                "The content is not used while the feature is off.",
                field=FEATURES_FIELD,
            )
        )
    return findings
