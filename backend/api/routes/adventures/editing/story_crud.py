"""Create/delete endpoints for quests, awards, and scripts."""

import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from backend.api.routes.adventures.editing.common import (
    _get_owned_adventure_or_404,
    _sanitize_editor_id,
)
from backend.api.routes.adventures.editing.schemas import (
    AwardCreateRequest,
    QuestCreateRequest,
    ScriptCreateRequest,
    StatusEffectUpsertRequest,
)
from backend.api.routes.adventures.schemas import (
    ScriptValidateRequest,
    ScriptValidateResponse,
)
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.rules.award_keys import normalize_award_key
from backend.engine.rules.game_clock import TIME_TRIGGER, to_minutes
from backend.engine.rules.status_effects import (
    MAX_STATUS_EFFECTS,
    STATUS_EFFECT_SCRIPT_FIELDS,
    normalize_effect_id,
    normalize_status_effect_def,
)
from backend.engine.scripting import SafeAstInterpreter
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Editor"])


_QUEST_LINK_FIELDS = (
    "required_item_id",
    "required_scene_id",
    "required_defeated_npc_id",
    "guard_expression",
    "sequence_id",
    "section_id",
)


def create_template_quest(adv: AdventureTemplate, payload: QuestCreateRequest) -> dict[str, Any]:
    """Validates and adds a quest (HTTP 4xx on bad input or a used id). Does not commit."""
    quest_id = _sanitize_editor_id(payload.id, "id")
    quests = list(adv.quests or [])
    if any(str(q.get("id") or "") == quest_id for q in quests):
        raise HTTPException(status_code=409, detail="quest id already exists")

    quest: dict[str, Any] = {
        "id": quest_id,
        "title": str(payload.title or "").strip(),
        "description": str(payload.description or "").strip(),
        "goal": str(payload.goal or "").strip(),
        "impact": str(payload.impact or "").strip(),
        "exp_reward": int(payload.exp_reward or 0),
        "is_main": bool(payload.is_main),
        "status": "open",
    }
    if not quest["title"]:
        raise HTTPException(status_code=400, detail="title is required")
    links = {f: str(getattr(payload, f) or "").strip() for f in _QUEST_LINK_FIELDS}
    quest.update({field: value for field, value in links.items() if value})
    adv.quests = [*quests, quest]
    return quest


@router.post("/{template_id}/editor/quest")
async def create_editor_quest(
    template_id: str,
    payload: QuestCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    quest = create_template_quest(adv, payload)
    await db.commit()
    return {"status": "success", "quest": quest}


@router.delete("/{template_id}/editor/quest/{quest_id}")
async def delete_editor_quest(
    template_id: str,
    quest_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    quest_id = _sanitize_editor_id(quest_id, "quest_id")

    quests = list(adv.quests or [])
    filtered = [q for q in quests if str(q.get("id") or "") != quest_id]
    if len(filtered) == len(quests):
        raise HTTPException(status_code=404, detail="Quest not found")

    adv.quests = filtered
    await db.commit()
    return {"status": "success", "deleted_quest_id": quest_id}


@router.post("/{template_id}/editor/award")
async def create_editor_award(
    template_id: str,
    payload: AwardCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)

    award_key = normalize_award_key(_sanitize_editor_id(payload.key, "key"))
    awards = list(adv.awards or [])
    if any(str(a.get("key") or "").upper() == award_key for a in awards):
        raise HTTPException(status_code=409, detail="award key already exists")

    award = {
        "key": award_key,
        "title": str(payload.title or "").strip(),
        "description": str(payload.description or "").strip(),
        "tier": payload.tier,
        "requirement": str(payload.requirement or "").strip(),
        "is_earned": bool(payload.is_earned),
    }
    if not award["title"]:
        raise HTTPException(status_code=400, detail="title is required")

    awards.append(award)
    adv.awards = awards
    await db.commit()
    return {"status": "success", "award": award}


@router.delete("/{template_id}/editor/award/{award_key}")
async def delete_editor_award(
    template_id: str,
    award_key: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    award_key = _sanitize_editor_id(award_key, "award_key")

    awards = list(adv.awards or [])
    filtered = [a for a in awards if str(a.get("key") or "") != award_key]
    if len(filtered) == len(awards):
        raise HTTPException(status_code=404, detail="Award not found")

    adv.awards = filtered
    await db.commit()
    return {"status": "success", "deleted_award_key": award_key}


@router.post("/{template_id}/editor/script/validate", response_model=ScriptValidateResponse)
async def validate_editor_script(
    template_id: str,
    payload: ScriptValidateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ScriptValidateResponse:
    """Validates python script syntax and security sandbox rules."""
    await _get_owned_adventure_or_404(db, template_id, current_user.id)
    errors = SafeAstInterpreter.check_syntax(payload.code)
    warnings: list[str] = []

    valid_triggers = {
        "on_init",
        "on_turn_start",
        "on_enter_scene",
        "on_interact",
        "on_turn_end",
        "on_logic_pass_done",
        "on_narration_done",
        "on_time_reached",
        "on_respawn",
        "on_rest",
        "on_conversation_heard",
        "on_enter_section",
        "on_leave_section",
    }
    if payload.trigger and payload.trigger not in valid_triggers:
        errors.append(
            f"Invalid trigger '{payload.trigger}'. Must be one of: {', '.join(sorted(valid_triggers))}."
        )
    if payload.trigger == TIME_TRIGGER and to_minutes(payload.target) is None:
        errors.append(
            "on_time_reached needs the elapsed in-game time as target, e.g. '90', '2h 30m' or '1d'."
        )

    return ScriptValidateResponse(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )


@router.get("/{template_id}/editor/scripts")
async def list_editor_scripts(
    template_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Returns all scripts of the adventure manifest."""
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    return {"status": "success", "scripts": list(adv.scripts or [])}


@router.get("/{template_id}/editor/script/{script_id}")
async def get_editor_script(
    template_id: str,
    script_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Returns a single script of the adventure manifest."""
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    script_id = _sanitize_editor_id(script_id, "script_id")

    script = next((s for s in adv.scripts or [] if str(s.get("id") or "") == script_id), None)
    if script is None:
        raise HTTPException(status_code=404, detail="Script not found")
    return {"status": "success", "script": script}


@router.post("/{template_id}/editor/script")
async def save_editor_script(
    template_id: str,
    payload: ScriptCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Creates or updates a single script in the adventure manifest."""
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)

    errors = SafeAstInterpreter.check_syntax(payload.code)
    if errors:
        raise HTTPException(status_code=400, detail="; ".join(errors))

    script_id = _sanitize_editor_id(payload.id or f"script_{uuid.uuid4().hex[:8]}", "script_id")
    scripts = list(adv.scripts)

    script_data = {
        "id": script_id,
        "name": str(payload.name or script_id).strip(),
        "trigger": str(payload.trigger or "on_turn_start").strip(),
        "target": str(payload.target).strip() if payload.target else None,
        "code": payload.code,
        "priority": int(payload.priority or 100),
        "is_active": bool(payload.is_active),
    }

    existing_idx = next(
        (i for i, s in enumerate(scripts) if str(s.get("id") or "") == script_id), None
    )
    if existing_idx is not None:
        scripts[existing_idx] = script_data
    else:
        scripts.append(script_data)

    adv.scripts = scripts
    await db.commit()
    return {"status": "success", "script": script_data, "scripts": scripts}


@router.delete("/{template_id}/editor/script/{script_id}")
async def delete_editor_script(
    template_id: str,
    script_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Deletes a script from the adventure manifest."""
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    script_id = _sanitize_editor_id(script_id, "script_id")

    scripts = list(adv.scripts)
    filtered = [s for s in scripts if str(s.get("id") or "") != script_id]
    if len(filtered) == len(scripts):
        raise HTTPException(status_code=404, detail="Script not found")

    adv.scripts = filtered
    await db.commit()
    return {"status": "success", "deleted_script_id": script_id, "scripts": filtered}


def _validate_status_effect_scripts(payload: StatusEffectUpsertRequest) -> None:
    for field in STATUS_EFFECT_SCRIPT_FIELDS:
        code = str(getattr(payload, field, "") or "").strip()
        if not code:
            continue
        errors = SafeAstInterpreter.check_syntax(code)
        if errors:
            raise HTTPException(status_code=400, detail=f"{field}: {errors[0]}")


@router.post("/{template_id}/editor/status-effect")
async def save_editor_status_effect(
    template_id: str,
    payload: StatusEffectUpsertRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Creates or updates one declarative status effect in the adventure's catalog."""
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)

    effect_id = normalize_effect_id(_sanitize_editor_id(payload.id, "id"))
    if not str(payload.name or "").strip():
        raise HTTPException(status_code=400, detail="name is required")
    _validate_status_effect_scripts(payload)

    effect_data = normalize_status_effect_def({**payload.model_dump(), "id": effect_id})
    if effect_data is None:
        raise HTTPException(status_code=400, detail="Invalid status effect definition")

    effects = list(adv.status_effects or [])
    existing_idx = next(
        (i for i, e in enumerate(effects) if normalize_effect_id(e.get("id")) == effect_id),
        None,
    )
    if existing_idx is not None:
        effects[existing_idx] = effect_data
    elif len(effects) >= MAX_STATUS_EFFECTS:
        raise HTTPException(
            status_code=400,
            detail=f"At most {MAX_STATUS_EFFECTS} status effects are allowed per adventure.",
        )
    else:
        effects.append(effect_data)

    adv.status_effects = effects
    flag_modified(adv, "status_effects")
    await db.commit()
    return {"status": "success", "status_effect": effect_data, "status_effects": effects}


@router.delete("/{template_id}/editor/status-effect/{effect_id}")
async def delete_editor_status_effect(
    template_id: str,
    effect_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Deletes a declarative status effect from the adventure's catalog."""
    adv = await _get_owned_adventure_or_404(db, template_id, current_user.id)
    target_id = normalize_effect_id(_sanitize_editor_id(effect_id, "effect_id"))

    effects = list(adv.status_effects or [])
    filtered = [e for e in effects if normalize_effect_id(e.get("id")) != target_id]
    if len(filtered) == len(effects):
        raise HTTPException(status_code=404, detail="Status effect not found")

    adv.status_effects = filtered
    flag_modified(adv, "status_effects")
    await db.commit()
    return {"status": "success", "deleted_effect_id": target_id, "status_effects": filtered}
