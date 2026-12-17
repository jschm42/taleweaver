"""Game Master context checks (docs/specs/gm_context.md).

The GM gets the premise and the active chapter, never the whole plot or the story text. An
adventure without a premise falls back to the plot (all twists included); a quest or award may
name its chapter, which must exist.
"""

from __future__ import annotations

from typing import Any

from backend.core.world_validation.context import ValidationContext, finding
from backend.schemas.validation import ValidationFinding


def check_premise(ctx: ValidationContext) -> list[ValidationFinding]:
    """Warn when the GM would get the whole plot because the premise is empty."""
    if str(ctx.adventure.get("premise") or "").strip():
        return []
    if not str(ctx.adventure.get("plot") or "").strip():
        return []
    return [
        finding(
            "warn",
            "premise_missing",
            "The adventure has no premise, so the Game Master gets the whole plot with every "
            "twist. Write a short premise (setting, starting situation, goal) and move chapter "
            "secrets into the chapters' GM briefs.",
            field="premise",
        )
    ]


def _entries(ctx: ValidationContext, key: str) -> list[dict[str, Any]]:
    entries = ctx.adventure.get(key)
    return [e for e in entries if isinstance(e, dict)] if isinstance(entries, list) else []


def check_chapter_refs(ctx: ValidationContext) -> list[ValidationFinding]:
    """A quest's or award's ``sequence_id`` must name an existing chapter."""
    chapter_ids = {str(s.get("id") or "") for s in _entries(ctx, "sequences")}
    findings: list[ValidationFinding] = []
    for kind, key, id_field in (("quest", "quests", "id"), ("award", "awards", "key")):
        for entry in _entries(ctx, key):
            ref = str(entry.get("sequence_id") or "").strip()
            if not ref or ref in chapter_ids:
                continue
            oid = str(entry.get(id_field) or "?")
            findings.append(
                finding(
                    "error",
                    f"{kind}_chapter_missing",
                    f"{kind.capitalize()} '{entry.get('title') or oid}' belongs to chapter "
                    f"'{ref}', which does not exist. The Game Master treats it as adventure-wide.",
                    location=f"{kind}:{oid}",
                    **{f"{kind}_id": oid, "sequence_id": ref},
                )
            )
    return findings
