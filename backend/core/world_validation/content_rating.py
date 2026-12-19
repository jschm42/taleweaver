"""Content rating check: every adventure should say whom it is made for."""

from __future__ import annotations

from backend.core.content_rating import normalize_age_rating, normalize_content_warnings
from backend.core.world_validation.context import ValidationContext, finding
from backend.schemas.validation import ValidationFinding


def check_content_rating(ctx: ValidationContext) -> list[ValidationFinding]:
    """Warn when the adventure has neither an age rating nor content warnings."""
    # 0 is a rating (all ages), so compare against None.
    if normalize_age_rating(ctx.adventure.get("age_rating")) is not None:
        return []
    if normalize_content_warnings(ctx.adventure.get("content_warnings")):
        return []
    return [
        finding(
            "warn",
            "content_rating_missing",
            "The adventure has neither an age rating nor content warnings. Players get no notice "
            "of its content, the narrator gets no age-based content rules, and servers reject "
            "unrated adventures by default. Set them under Content rating on the Overview page.",
            field="age_rating",
        )
    ]
