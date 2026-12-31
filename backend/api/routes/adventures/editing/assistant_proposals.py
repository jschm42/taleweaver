"""Prepares proposals for the author: the current value of every field, and what a deletion hits."""

from typing import Any

from backend.api.routes.adventures.editing.ai_fix_delete import deleted_kind, is_delete_type
from backend.api.routes.adventures.editing.ai_fix_soft_rules import parse_soft_rule_key
from backend.api.routes.adventures.editing.assistant_references import find_references
from backend.api.routes.adventures.editing.assistant_world import WorldRow, find_row
from backend.schemas.assistant import AssistantPatch, AssistantProposal
from backend.schemas.validation import FixProposal, FixProposalEntityPatch, FixTargetType

# Patch fields whose stored field has another name.
_STORED_NAMES = {"locked": "is_locked"}


def _target_row(rows: list[WorldRow], patch: FixProposalEntityPatch) -> WorldRow | None:
    kind: FixTargetType | str = patch.target_type
    if is_delete_type(kind):
        kind = deleted_kind(kind)
    row = find_row(rows, kind, patch.target_id)
    if row is not None or kind != "protagonist":
        return row
    return next((r for r in rows if r.kind == "protagonist"), None)


def _current_value(row: WorldRow, field: str) -> Any:
    soft_rule = parse_soft_rule_key(field)
    if soft_rule:
        rules = row.data.get("soft_rules") or []
        rule = next((r for r in rules if str(r.get("id")).upper() == soft_rule[0].upper()), {})
        return rule.get(soft_rule[1])
    if field in row.data:
        return row.data[field]
    return row.data.get(_STORED_NAMES.get(field, field))


def _describe_patch(rows: list[WorldRow], patch: FixProposalEntityPatch) -> AssistantPatch:
    row = _target_row(rows, patch)
    if row is None:
        return AssistantPatch(**patch.model_dump())
    return AssistantPatch(
        **patch.model_dump(),
        target_name=row.name,
        previous={name: _current_value(row, name) for name in patch.field_updates},
        used_by=find_references(rows, row) if is_delete_type(patch.target_type) else [],
    )


def _merged(patches: list[FixProposalEntityPatch]) -> list[FixProposalEntityPatch]:
    """One patch per element: models sometimes send a patch for every field."""
    merged: dict[tuple[str, str], FixProposalEntityPatch] = {}
    for patch in patches:
        key = (patch.target_type, str(patch.target_id or "").upper())
        first = merged.get(key)
        if first is None:
            merged[key] = patch
            continue
        merged[key] = first.model_copy(
            update={
                "description": f"{first.description} {patch.description}".strip(),
                "field_updates": {**first.field_updates, **patch.field_updates},
            }
        )
    return list(merged.values())


def describe_proposals(
    proposals: list[FixProposal], rows: list[WorldRow]
) -> list[AssistantProposal]:
    return [
        AssistantProposal(
            title=p.title,
            summary=p.summary,
            rationale=p.rationale,
            patches=[_describe_patch(rows, patch) for patch in _merged(p.patches)],
        )
        for p in proposals
    ]
