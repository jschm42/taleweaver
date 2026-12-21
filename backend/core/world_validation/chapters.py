"""Dynamic progression: every chapter needs something that starts it."""

from __future__ import annotations

import json
import re
from typing import Any

from backend.core.world_validation.context import ValidationContext, finding
from backend.schemas.validation import ValidationFinding

_START_CALL = re.compile(r"\bsequences?\.start\(\s*(?:sequence_id\s*=\s*)?(.)", re.IGNORECASE)


def _is_dynamic(adventure: dict[str, Any]) -> bool:
    mode = adventure.get("sequence_progression_mode") or adventure.get("sequence_progression")
    return str(mode or "").strip().lower() == "dynamic"


def _script_starts(text: str, sequence_id: str) -> bool:
    quoted = (
        rf"\bsequences?\.start\(\s*(?:sequence_id\s*=\s*)?\\?['\"]{re.escape(sequence_id)}\\?['\"]"
    )
    return bool(re.search(quoted, text, flags=re.IGNORECASE))


def _starts_computed_ids(text: str) -> bool:
    """A script starts a chapter by variable, so any chapter may be meant."""
    return any(match.group(1) not in "'\"\\" for match in _START_CALL.finditer(text))


def check_dynamic_chapter_starts(ctx: ValidationContext) -> list[ValidationFinding]:
    """In dynamic mode no chapter starts on its own, not even the first one."""
    if not _is_dynamic(ctx.adventure):
        return []
    # Scripts live in many places (adventure, sequences, scenes, entities); search all text,
    # but not the stored manifest, which may still hold deleted scripts.
    adventure = {k: v for k, v in ctx.adventure.items() if k != "original_manifest"}
    text = json.dumps({**ctx.raw, "adventure": adventure}, default=str)
    if _starts_computed_ids(text):
        return []
    findings: list[ValidationFinding] = []
    for seq in ctx.adventure.get("sequences") or []:
        if not isinstance(seq, dict) or str(seq.get("activation_scene_id") or "").strip():
            continue
        seq_id = str(seq.get("id") or "").strip()
        if not seq_id or _script_starts(text, seq_id):
            continue
        findings.append(
            finding(
                "warn",
                "dynamic_chapter_never_starts",
                f"Chapter '{seq.get('title') or seq_id}' never starts: in dynamic mode it needs an "
                f"activation scene or a script that calls tw.sequences.start('{seq_id}').",
                location=f"sequence:{seq_id}",
                sequence_id=seq_id,
            )
        )
    return findings
