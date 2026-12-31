"""Structural findings an edit introduced: what the validator reports after it but not before."""

from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.payload import _build_adventure_editor_assets
from backend.api.routes.adventures.editing.validation import _finding_signature
from backend.core.world_validator import validate_adventure
from backend.schemas.validation import ValidationFinding


async def structural_findings(db: AsyncSession, template_id: str) -> list[ValidationFinding]:
    return validate_adventure(await _build_adventure_editor_assets(template_id, db))


async def finding_signatures(db: AsyncSession, template_id: str) -> set[str]:
    return {_finding_signature(f) for f in await structural_findings(db, template_id)}


async def new_findings(
    db: AsyncSession, template_id: str, known: set[str]
) -> list[ValidationFinding]:
    """Findings that are not in ``known``, the signatures from before the edit."""
    findings = await structural_findings(db, template_id)
    return [f for f in findings if _finding_signature(f) not in known]
