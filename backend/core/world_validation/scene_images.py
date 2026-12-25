"""Scene images for other times of the day need the clock to be shown."""

from __future__ import annotations

from backend.core.world_validation.context import ValidationContext, finding
from backend.engine.rules.scene_image_variants import normalize_variants
from backend.engine.time.day_clock import has_time_of_day
from backend.schemas.validation import ValidationFinding


def check_variants_clock(ctx: ValidationContext) -> list[ValidationFinding]:
    """One warning when scenes have dawn/dusk/night images but there is no time of day."""
    scenes = [s for s in ctx.scenes if normalize_variants(s.get("image_variants"))]
    if not scenes:
        return []
    if ctx.adventure.get("clock_enabled") is not True:
        reason = "the clock is switched off. Switch it on in the time settings"
    elif not has_time_of_day(ctx.adventure.get("time_system")):
        reason = "the time system has no time of day. Use the day and time clock"
    else:
        return []
    names = ", ".join(str(s.get("label") or s.get("name") or s.get("id")) for s in scenes)
    return [
        finding(
            "warn",
            "scene_variants_without_clock",
            f"The dawn, dusk and night images ({names}) are only shown by scripts: {reason}.",
            field="clock_enabled",
        )
    ]
