"""Steps the file import and the card library install share."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.cards_access import build_user_card_catalog
from backend.engine.cards.packages.plan import Action, Collection, ImportPlan
from backend.engine.cards.packages.store import carry_out, load_collection
from backend.models.user import User


async def own_collection(db: AsyncSession, user: User) -> Collection:
    return await load_collection(db, user.id, await build_user_card_catalog(db, user))


async def import_package(
    db: AsyncSession,
    user_id: str,
    plan: ImportPlan,
    own: Collection,
    decisions: Optional[dict[str, Action]] = None,
    deck_decision: Optional[Action] = None,
) -> dict[str, Any]:
    """Carries out ``plan`` and describes what changed; lets ``PackageError`` through."""
    try:
        result = await carry_out(
            db, user_id, plan, own, decisions=decisions, deck_decision=deck_decision
        )
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409, detail="Your collection changed in the meantime. Start again."
        ) from exc
    return {
        "added": result.added,
        "updated": result.updated,
        "kept": result.kept,
        "pictures": result.pictures,
        "deck_id": result.deck_id,
        "deck_action": result.deck_action.value if result.deck_action else None,
    }
