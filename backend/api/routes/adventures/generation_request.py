"""The settings an adventure was requested with, so a failed generation can be edited and retried.

``GET /{template_id}/generation-request`` returns them to the owner; the "Generate adventure" page
fills its form from the answer. The request is stored with the template until the generation
succeeds (``AdventureTemplate.generation_request``).
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.schemas import CreateAdventureTemplatePayload
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User

router = APIRouter(tags=["Adventures"])

_NOT_STORED = {"id", "original_manifest", "skip_generation"}


def stored_request(payload: CreateAdventureTemplatePayload) -> dict[str, Any]:
    """The create request as JSON, without the id and the imported manifest."""
    return payload.model_dump(mode="json", exclude=_NOT_STORED)


def request_of(adventure: AdventureTemplate) -> dict[str, Any]:
    """The stored request; older adventures only have the settings kept in template columns."""
    if adventure.generation_request:
        return dict(adventure.generation_request)
    columns = set(AdventureTemplate.__table__.columns.keys())
    fields = CreateAdventureTemplatePayload.model_fields.keys() - _NOT_STORED
    return {key: getattr(adventure, key) for key in fields & columns}


@router.get("/{template_id}/generation-request")
async def get_generation_request(
    template_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Story idea and settings of an own adventure, for editing and generating it again."""
    result = await db.execute(
        select(AdventureTemplate).where(
            AdventureTemplate.id == template_id, AdventureTemplate.owner_id == current_user.id
        )
    )
    adventure = result.scalars().first()
    if not adventure:
        raise HTTPException(status_code=404, detail="AdventureTemplate not found.")
    return request_of(adventure)
