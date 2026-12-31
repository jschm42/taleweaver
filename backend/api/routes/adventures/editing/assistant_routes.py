"""Endpoints of the AI assistant in the adventure editor.

Answers questions about the adventure and proposes changes. Proposals run through the AI fix
pipeline: the same provider chain, sanitizer (allowlists + length limits) and patch applier.
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.adventures.editing.ai_fix_apply import _apply_patches, _apply_result
from backend.api.routes.adventures.editing.ai_fix_context import _summarize_world_for_fix
from backend.api.routes.adventures.editing.ai_fix_delete import (
    SEPARATE_MESSAGE,
    apply_delete_patch,
    is_delete_type,
)
from backend.api.routes.adventures.editing.ai_fix_limits import format_length_limits
from backend.api.routes.adventures.editing.ai_fix_llm import (
    _AllProvidersFailedError,
    _generate_llm_proposals,
    _summarize_outcomes,
)
from backend.api.routes.adventures.editing.ai_fix_sanitize import sanitize_proposals
from backend.api.routes.adventures.editing.assistant_changes import record_change, undo_change
from backend.api.routes.adventures.editing.assistant_context import build_context
from backend.api.routes.adventures.editing.assistant_findings import page_findings
from backend.api.routes.adventures.editing.assistant_history import (
    format_messages,
    shorten_history,
)
from backend.api.routes.adventures.editing.assistant_proposals import describe_proposals
from backend.api.routes.adventures.editing.assistant_world import WorldRow, world_rows
from backend.api.routes.adventures.editing.common import _get_owned_adventure_or_404
from backend.api.routes.adventures.editing.new_findings import finding_signatures, new_findings
from backend.api.routes.adventures.editing.payload import _build_adventure_editor_assets
from backend.api.routes.adventures.schemas import AISuggestFixProposal
from backend.core.assistant_prompts import ASSISTANT_SYSTEM_PROMPT
from backend.core.auth import get_current_user
from backend.core.config import settings
from backend.core.database import get_db
from backend.core.world_validator import validate_adventure
from backend.engine.adventures.template_state import read_template_state
from backend.engine.turn.prompt_token_budget import estimate_tokens
from backend.models.user import User
from backend.schemas.assistant import (
    ASSISTANT_REPLY_MAX,
    AssistantApplyRequest,
    AssistantApplyResponse,
    AssistantPageInfo,
    AssistantPageInfoRequest,
    AssistantRequest,
    AssistantResponse,
    AssistantTokens,
    AssistantUndoResponse,
    ContextLevel,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Editor"])

_MAX_PROPOSALS = 3
_TIMEOUT_MESSAGE = "The AI service did not respond in time. Please retry in a moment."
_UNAVAILABLE_MESSAGE = "The AI service is currently unavailable. Please retry in a moment."
_STALE_MESSAGE = "The proposal references elements that no longer exist. Please ask again."
_SUGGESTED_NOTE = (
    "The newest message was picked from the editor's list of English suggestions. Answer in the "
    "language of the author's own earlier messages, or in English when there are none.\n"
)
_SYSTEM_PROMPT = ASSISTANT_SYSTEM_PROMPT + format_length_limits()


class _AssistantLLMResponse(BaseModel):
    """Raw LLM wrapper."""

    answer: str = ""
    proposals: list[AISuggestFixProposal] = Field(default_factory=list)


def _user_prompt(context: str, payload: AssistantRequest, summary: str, covered: int) -> str:
    parts = [context]
    if summary:
        parts.append(f"=== EARLIER CONVERSATION (summary) ===\n{summary}\n")
    recent = payload.history[covered:]
    if recent:
        parts.append(f"=== CONVERSATION ===\n{format_messages(recent)}\n")
    if payload.suggested:
        parts.append(_SUGGESTED_NOTE)
    parts.append(
        f"=== NEWEST MESSAGE OF THE AUTHOR ===\n{payload.message.strip()}\n\n"
        "Return ONLY the JSON object with the keys 'answer' and 'proposals'."
    )
    return "\n".join(parts)


def _failure_message(exc: Exception, template_id: str) -> str:
    """User-facing, provider-neutral message for a failed assistant call (logged here)."""
    if isinstance(exc, _AllProvidersFailedError):
        logger.warning("Assistant unavailable for %s: %s", template_id, exc)
        return _summarize_outcomes(exc.outcomes)
    if isinstance(exc, TimeoutError):
        logger.warning("Assistant timed out for %s: %s", template_id, exc)
        return _TIMEOUT_MESSAGE
    logger.exception("Assistant failed for %s: %s", template_id, exc)
    return _UNAVAILABLE_MESSAGE


def _fill_reply(
    response: AssistantResponse,
    wrapper: Any,
    world: dict[str, Any],
    rows: list[WorldRow],
    template_id: str,
) -> None:
    """Take over the model's answer and the proposals that pass the checks."""
    response.answer = str(getattr(wrapper, "answer", "") or "").strip()[:ASSISTANT_REPLY_MAX]
    raw_proposals = list(getattr(wrapper, "proposals", None) or [])[:_MAX_PROPOSALS]
    sanitized = sanitize_proposals(raw_proposals, world, allow_create=True)
    response.proposals = describe_proposals(sanitized.proposals, rows)
    if sanitized.rejected:
        logger.warning(
            "Assistant proposals for %s: kept %d of %d, rejected: %s",
            template_id,
            len(sanitized.proposals),
            len(raw_proposals),
            "; ".join(sanitized.rejected),
        )
    if raw_proposals and not sanitized.proposals:
        response.error = sanitized.error_message()
    elif not response.answer and not sanitized.proposals:
        response.error = _UNAVAILABLE_MESSAGE


@router.post("/{template_id}/editor/assistant", response_model=AssistantResponse)
async def ask_assistant(
    template_id: str,
    payload: AssistantRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Answer one message of the author, optionally with change proposals.

    Nothing is stored: the client sends the conversation along. Failures of the model come
    back as HTTP 200 with a short ``error`` text.
    """
    await _get_owned_adventure_or_404(db, template_id, current_user.id)
    assets = await _build_adventure_editor_assets(template_id, db)
    world = _summarize_world_for_fix(assets)
    context = build_context(
        assets, world, page=payload.page, message=payload.message, level=payload.context_level
    )
    summary, covered = await shorten_history(current_user, payload.history, payload.history_summary)
    response = AssistantResponse(history_summary=summary, summarized_messages=covered)
    try:
        wrapper, _served_provider = await _generate_llm_proposals(
            user_prompt=_user_prompt(context, payload, summary, covered),
            current_user=current_user,
            response_model=_AssistantLLMResponse,
            gm_kwargs={"system_prompt": _SYSTEM_PROMPT},
            timeout_seconds=settings.AI_FIX_SUGGEST_TIMEOUT_SECONDS,
            allow_fallback=True,
        )
    except Exception as exc:
        response.error = _failure_message(exc, template_id)
        return response
    _fill_reply(response, wrapper, world, world_rows(assets), template_id)
    return response


@router.post("/{template_id}/editor/assistant/page-info", response_model=AssistantPageInfo)
async def describe_page(
    template_id: str,
    payload: AssistantPageInfoRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Prompt size of both context levels and the findings of the open page (no LLM call)."""
    await _get_owned_adventure_or_404(db, template_id, current_user.id)
    assets = await _build_adventure_editor_assets(template_id, db)
    world = _summarize_world_for_fix(assets)

    def tokens(level: ContextLevel) -> int:
        context = build_context(assets, world, page=payload.page, message="", level=level)
        return estimate_tokens(_SYSTEM_PROMPT + context)

    return AssistantPageInfo(
        tokens=AssistantTokens(page=tokens("page"), adventure=tokens("adventure")),
        findings=page_findings(validate_adventure(assets), payload.page),
    )


@router.post(
    "/{template_id}/editor/assistant/apply",
    response_model=AssistantApplyResponse,
)
async def apply_assistant_proposal(
    template_id: str,
    payload: AssistantApplyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Apply the chosen proposal; its patches are authoritative (no LLM call)."""
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    patches = payload.proposal.patches or []
    if not patches:
        return AssistantApplyResponse(
            status="no_op", message="The selected proposal contained no patches to apply."
        )
    known = await finding_signatures(db, template_id)
    before = await read_template_state(db, template_id)
    if any(is_delete_type(p.target_type) for p in patches):
        if len(patches) > 1:
            raise HTTPException(status_code=400, detail=SEPARATE_MESSAGE.capitalize() + ".")
        applied_tags = [await apply_delete_patch(db, template_id, patches[0], current_user)]
        failed_resolution = False
    else:
        applied_tags, failed_resolution = await _apply_patches(
            db, template_id, adv, patches, allow_create=True
        )

    status, message = _apply_result(len(applied_tags), len(patches), failed_resolution)
    if not applied_tags:
        await db.rollback()
        return AssistantApplyResponse(
            status=status, message=_STALE_MESSAGE if failed_resolution else message
        )
    change_id = await record_change(db, template_id, payload.proposal.title, before)
    await db.commit()
    return AssistantApplyResponse(
        status=status,
        applied_targets=applied_tags,
        message=message,
        change_id=change_id,
        new_findings=await new_findings(db, template_id, known),
    )


@router.post(
    "/{template_id}/editor/assistant/changes/{change_id}/undo",
    response_model=AssistantUndoResponse,
)
async def undo_assistant_change(
    template_id: str,
    change_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Take an applied proposal back; 409 when one of its values was changed again since."""
    await _get_owned_adventure_or_404(db, template_id, current_user.id)
    known = await finding_signatures(db, template_id)
    change = await undo_change(db, template_id, change_id)
    title = change.title
    await db.commit()
    return AssistantUndoResponse(
        title=title, new_findings=await new_findings(db, template_id, known)
    )
