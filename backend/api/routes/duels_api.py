"""Standalone portal Talewyrd duel endpoints (`/api/duels`)."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any, Literal, Optional

import uuid6
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.routes.cards_access import (
    build_user_card_catalog,
    owned_deck,
    owned_duel,
    require_talewyrd_enabled,
)
from backend.api.routes.user_character_access import owned_character
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.cards.ai import run_opponent_turn
from backend.engine.cards.banter import duel_mood, generate_opponent_line
from backend.engine.cards.base_set import STARTER_DECKS, random_fitting_starter
from backend.engine.cards.effects import append_log
from backend.engine.cards.models import (
    AiSkill,
    AiStyle,
    CardDefinition,
    DeckDefinition,
    DeckEntry,
    DieDefinition,
    DuelSide,
    RulesVariant,
    TurnPhase,
    default_dice_bag,
)
from backend.engine.cards.runner import DuelRunner, RuleViolationError
from backend.engine.cards.state import DuelAction, MatchState, public_match_view
from backend.engine.cards.validation import validate_deck
from backend.models.card_duel import CardDuel
from backend.models.user import User
from backend.models.user_card_deck import UserCardDeck
from backend.models.user_character import UserCharacter

router = APIRouter(
    prefix="/duels",
    tags=["Talewyrd Duels"],
    dependencies=[Depends(require_talewyrd_enabled)],
)

_RUNNER = DuelRunner()


class CreateDuelPayload(BaseModel):
    player_deck_id: str = Field(min_length=1, max_length=64)
    opponent_character_id: str = Field(min_length=1, max_length=36)
    opponent_deck_mode: Literal["deck", "starter", "random", "favorite"] = "random"
    opponent_deck_id: Optional[str] = Field(default=None, max_length=64)
    save_favorite_deck: bool = False
    skill: AiSkill = AiSkill.ADEPT
    style: AiStyle = AiStyle.AGGRESSIVE
    variant: RulesVariant = RulesVariant.QUICK


class RemarkPayload(BaseModel):
    message: str = Field(min_length=1, max_length=240)


def _deck_from_row(row: UserCardDeck) -> DeckDefinition:
    return DeckDefinition(
        id=row.id,
        name=row.name,
        description=row.description or "",
        variant=RulesVariant(row.variant or RulesVariant.STANDARD.value),
        cards=[DeckEntry.model_validate(e) for e in (row.cards or [])],
        dice_bag=[DieDefinition.model_validate(d) for d in (row.dice_bag or [])]
        or default_dice_bag(),
        style=row.image_style,
    )


async def _resolve_deck_by_id(db: AsyncSession, deck_id: str, user: User) -> DeckDefinition:
    starter = STARTER_DECKS.get(deck_id)
    if starter is not None:
        return starter.model_copy(deep=True)
    row = await owned_deck(db, deck_id, user)
    return _deck_from_row(row)


async def _resolve_opponent_deck(
    db: AsyncSession,
    payload: CreateDuelPayload,
    character: UserCharacter,
    user: User,
) -> DeckDefinition:
    if payload.opponent_deck_mode == "favorite" and character.favorite_deck_id:
        try:
            deck = await _resolve_deck_by_id(db, character.favorite_deck_id, user)
            if deck.variant is payload.variant:
                return deck
        except HTTPException:
            pass
    if payload.opponent_deck_mode in ("deck", "starter") and payload.opponent_deck_id:
        return await _resolve_deck_by_id(db, payload.opponent_deck_id, user)
    return random_fitting_starter(payload.variant, secrets.randbits(31))


def _validated_deck(
    deck: DeckDefinition,
    catalog: dict[str, CardDefinition],
    variant: RulesVariant,
    label: str,
) -> None:
    if deck.variant is not variant:
        raise HTTPException(
            status_code=400,
            detail=f"{label} '{deck.name}' is built for {deck.variant.value} mode, not {variant.value}.",
        )
    result = validate_deck(deck, catalog)
    if not result.valid:
        raise HTTPException(
            status_code=400,
            detail=f"{label} '{deck.name}' is invalid: {'; '.join(result.errors)}",
        )


def _latest_banter(state: MatchState) -> Optional[str]:
    for entry in reversed(state.log):
        if entry.kind == "banter":
            return entry.text
    return None


def _duel_summary(duel: CardDuel) -> dict[str, Any]:
    return {
        "id": duel.id,
        "status": duel.status,
        "variant": duel.variant,
        "player_deck_id": duel.player_deck_id,
        "player_deck_name": duel.player_deck_name,
        "opponent_character_id": duel.opponent_character_id,
        "opponent_name": duel.opponent_name,
        "opponent_portrait": duel.opponent_portrait,
        "opponent_deck_id": duel.opponent_deck_id,
        "opponent_deck_name": duel.opponent_deck_name,
        "opponent_skill": duel.opponent_skill,
        "opponent_style": duel.opponent_style,
        "turns_played": duel.turns_played,
        "created_at": duel.created_at.isoformat() if duel.created_at else None,
        "finished_at": duel.finished_at.isoformat() if duel.finished_at else None,
    }


def _duel_response(duel: CardDuel, state: MatchState) -> dict[str, Any]:
    return {
        **_duel_summary(duel),
        "match": public_match_view(state, DuelSide.PLAYER),
        "legal_actions": [
            action.model_dump()
            for action in (
                _RUNNER.legal_actions(state)
                if state.phase is not TurnPhase.FINISHED and state.active_side is DuelSide.PLAYER
                else []
            )
        ],
        "latest_banter": _latest_banter(state),
    }


def _sync_duel_status(duel: CardDuel, state: MatchState) -> None:
    duel.turns_played = state.round_number
    duel.state_json = state.model_dump(mode="json")
    if state.phase is TurnPhase.FINISHED:
        duel.status = "won" if state.winner is DuelSide.PLAYER else "lost"
        if duel.finished_at is None:
            duel.finished_at = datetime.now(UTC)


async def _load_opponent_sheet(db: AsyncSession, duel: CardDuel, user: User) -> dict[str, Any]:
    if not duel.opponent_character_id:
        return {"name": duel.opponent_name}
    try:
        char = await owned_character(db, duel.opponent_character_id, user)
        return dict(char.sheet or {"name": duel.opponent_name})
    except HTTPException:
        return {"name": duel.opponent_name}


@router.get("")
async def list_duels(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    result = await db.execute(
        select(CardDuel)
        .where(CardDuel.user_id == current_user.id)
        .order_by(CardDuel.updated_at.desc())
        .limit(100)
    )
    rows = list(result.scalars())
    active = [_duel_summary(r) for r in rows if r.status == "active"]
    recent = [_duel_summary(r) for r in rows if r.status != "active"][:20]
    total_wins = 0
    total_losses = 0
    by_opponent: dict[str, dict[str, Any]] = {}
    by_deck: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row.status not in ("won", "lost"):
            continue
        is_win = row.status == "won"
        total_wins += 1 if is_win else 0
        total_losses += 0 if is_win else 1
        opp_key = row.opponent_character_id or row.opponent_name
        opp_bucket = by_opponent.setdefault(
            opp_key, {"name": row.opponent_name, "wins": 0, "losses": 0}
        )
        opp_bucket["wins" if is_win else "losses"] += 1
        deck_key = row.player_deck_id or row.player_deck_name
        deck_bucket = by_deck.setdefault(
            deck_key, {"name": row.player_deck_name, "wins": 0, "losses": 0}
        )
        deck_bucket["wins" if is_win else "losses"] += 1
    return {
        "active_duels": active,
        "recent_duels": recent,
        "stats": {
            "total_wins": total_wins,
            "total_losses": total_losses,
            "by_opponent": by_opponent,
            "by_deck": by_deck,
        },
    }


@router.post("", status_code=201)
async def create_duel(
    payload: CreateDuelPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    catalog = await build_user_card_catalog(db, current_user)
    character = await owned_character(db, payload.opponent_character_id, current_user)
    player_deck = await _resolve_deck_by_id(db, payload.player_deck_id, current_user)
    _validated_deck(player_deck, catalog, payload.variant, "Player deck")
    opponent_deck = await _resolve_opponent_deck(db, payload, character, current_user)
    _validated_deck(opponent_deck, catalog, payload.variant, "Opponent deck")

    if payload.save_favorite_deck and payload.opponent_deck_mode != "random":
        character.favorite_deck_id = opponent_deck.id

    state = _RUNNER.start_match(player_deck, opponent_deck, catalog, variant=payload.variant)
    sheet = dict(character.sheet or {})
    opening_line = await generate_opponent_line(
        current_user, sheet, "opening", [e.text for e in state.log], seed=state.seed
    )
    append_log(state, "banter", opening_line, DuelSide.OPPONENT)

    duel = CardDuel(
        id=str(uuid6.uuid7()),
        user_id=current_user.id,
        status="active",
        variant=payload.variant.value,
        player_deck_id=player_deck.id,
        player_deck_name=player_deck.name,
        opponent_character_id=character.id,
        opponent_name=str(sheet.get("name") or "Opponent"),
        opponent_portrait=sheet.get("profile_image"),
        opponent_deck_id=opponent_deck.id,
        opponent_deck_name=opponent_deck.name,
        opponent_skill=payload.skill.value,
        opponent_style=payload.style.value,
        state_json=state.model_dump(mode="json"),
        turns_played=state.round_number,
    )
    db.add(duel)
    await db.commit()
    await db.refresh(duel)
    return _duel_response(duel, state)


async def _refresh_catalog_art(db: AsyncSession, user: User, state: MatchState) -> None:
    latest = await build_user_card_catalog(db, user)
    for cid, card in state.card_catalog.items():
        fresh = latest.get(cid)
        if fresh is not None:
            card.image_url = fresh.image_url
            card.image_style = fresh.image_style


@router.get("/{duel_id}")
async def get_duel(
    duel_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    duel = await owned_duel(db, duel_id, current_user)
    state = MatchState.model_validate(duel.state_json)
    await _refresh_catalog_art(db, current_user, state)
    return _duel_response(duel, state)


@router.post("/{duel_id}/action")
async def apply_duel_action(
    duel_id: str,
    action: DuelAction,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    duel = await owned_duel(db, duel_id, current_user)
    state = MatchState.model_validate(duel.state_json)
    if state.phase is TurnPhase.FINISHED:
        raise HTTPException(status_code=400, detail="This duel has already ended.")
    if state.active_side is not DuelSide.PLAYER:
        raise HTTPException(status_code=400, detail="It is not your turn.")

    try:
        state = _RUNNER.apply_action(state, action)
    except RuleViolationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if state.phase is not TurnPhase.FINISHED and state.active_side is DuelSide.OPPONENT:
        state = run_opponent_turn(
            state,
            skill=AiSkill(duel.opponent_skill),
            style=AiStyle(duel.opponent_style),
            runner=_RUNNER,
        )

    should_banter = state.phase is TurnPhase.FINISHED or (
        state.round_number - state.last_banter_round >= 2 and action.kind == "end_turn"
    )
    if should_banter:
        sheet = await _load_opponent_sheet(db, duel, current_user)
        mood = duel_mood(
            state.players[DuelSide.PLAYER].vitality,
            state.players[DuelSide.OPPONENT].vitality,
            state.winner.value if state.winner else None,
        )
        line = await generate_opponent_line(
            current_user, sheet, mood, [e.text for e in state.log], seed=state.seed + state.rng_step
        )
        append_log(state, "banter", line, DuelSide.OPPONENT)
        state.last_banter_round = state.round_number

    await _refresh_catalog_art(db, current_user, state)
    _sync_duel_status(duel, state)
    await db.commit()
    await db.refresh(duel)
    return _duel_response(duel, state)


@router.post("/{duel_id}/remark")
async def send_duel_remark(
    duel_id: str,
    payload: RemarkPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    duel = await owned_duel(db, duel_id, current_user)
    state = MatchState.model_validate(duel.state_json)
    remark = payload.message.strip()
    if not remark:
        raise HTTPException(status_code=400, detail="Enter a remark first.")
    append_log(state, "remark", f"You: {remark}", DuelSide.PLAYER)
    sheet = await _load_opponent_sheet(db, duel, current_user)
    mood = duel_mood(
        state.players[DuelSide.PLAYER].vitality,
        state.players[DuelSide.OPPONENT].vitality,
        state.winner.value if state.winner else None,
    )
    reply = await generate_opponent_line(
        current_user,
        sheet,
        "reply" if mood == "even" else mood,
        [e.text for e in state.log],
        player_remark=remark,
        seed=state.seed + len(state.log),
    )
    append_log(state, "banter", reply, DuelSide.OPPONENT)
    await _refresh_catalog_art(db, current_user, state)
    duel.state_json = state.model_dump(mode="json")
    await db.commit()
    await db.refresh(duel)
    return _duel_response(duel, state)


@router.delete("/{duel_id}", status_code=204)
async def delete_duel(
    duel_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    duel = await owned_duel(db, duel_id, current_user)
    await db.delete(duel)
    await db.commit()
