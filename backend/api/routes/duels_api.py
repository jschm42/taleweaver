"""Standalone portal Talewyrd duel endpoints (`/api/duels`)."""

from __future__ import annotations

import asyncio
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
    deck_from_row,
    duel_summary,
    owned_deck,
    owned_duel,
    refresh_catalog_art,
    require_talewyrd_enabled,
    sheet_voice,
)
from backend.api.routes.user_character_access import owned_character
from backend.core.auth import get_current_user
from backend.core.database import get_db
from backend.engine.cards.ai import run_opponent_turn
from backend.engine.cards.banter import duel_mood, generate_opponent_line
from backend.engine.cards.base_set import STARTER_DECKS, random_fitting_starter
from backend.engine.cards.dice_sets import (
    DEFAULT_DICE,
    DICE_PRESETS,
    DICE_SETS,
    build_dice_bag,
)
from backend.engine.cards.fighter_remarks import (
    add_fighter_remarks,
    deck_fighters,
    prepare_fighter_remarks,
)
from backend.engine.cards.match_log import append_log
from backend.engine.cards.models import (
    MAX_DICE_BAG,
    AiSkill,
    AiStyle,
    CardDefinition,
    DeckDefinition,
    DuelSide,
    RulesVariant,
    TurnPhase,
)
from backend.engine.cards.runner import DuelRunner, RuleViolationError
from backend.engine.cards.state import DuelAction, MatchState, public_match_view
from backend.engine.cards.validation import validate_deck
from backend.models.card_duel import CardDuel
from backend.models.user import User
from backend.models.user_character import UserCharacter

router = APIRouter(
    prefix="/duels",
    tags=["Talewyrd Duels"],
    dependencies=[Depends(require_talewyrd_enabled)],
)

_RUNNER = DuelRunner()


class CreateDuelPayload(BaseModel):
    player_character_id: Optional[str] = Field(default=None, min_length=1, max_length=36)
    player_deck_id: str = Field(min_length=1, max_length=64)
    opponent_character_id: str = Field(min_length=1, max_length=36)
    opponent_deck_mode: Literal["deck", "starter", "random", "favorite"] = "random"
    opponent_deck_id: Optional[str] = Field(default=None, max_length=64)
    save_favorite_deck: bool = False
    skill: AiSkill = AiSkill.ADEPT
    style: AiStyle = AiStyle.AGGRESSIVE
    variant: RulesVariant = RulesVariant.QUICK
    # Preset ids of the dice both sides roll (see ``dice_sets``).
    dice: list[str] = Field(default_factory=lambda: list(DEFAULT_DICE), max_length=MAX_DICE_BAG)
    fighter_remarks: bool = False


class RemarkPayload(BaseModel):
    message: str = Field(min_length=1, max_length=240)


async def _resolve_deck_by_id(db: AsyncSession, deck_id: str, user: User) -> DeckDefinition:
    starter = STARTER_DECKS.get(deck_id)
    if starter is not None:
        return starter.model_copy(deep=True)
    row = await owned_deck(db, deck_id, user)
    return deck_from_row(row)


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


def _duel_response(
    duel: CardDuel, state: MatchState, opponent_voice: Optional[str] = None
) -> dict[str, Any]:
    return {
        **duel_summary(duel),
        "opponent_voice": opponent_voice,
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


def _draw_first_side() -> DuelSide:
    return secrets.choice((DuelSide.PLAYER, DuelSide.OPPONENT))


def _play_opponent_turn(state: MatchState, skill: AiSkill, style: AiStyle) -> MatchState:
    """The opponent's whole turn when it is theirs, otherwise ``state`` as it is."""
    if state.phase is TurnPhase.FINISHED or state.active_side is not DuelSide.OPPONENT:
        return state
    return run_opponent_turn(state, skill=skill, style=style, runner=_RUNNER)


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
    active = [duel_summary(r) for r in rows if r.status == "active"]
    recent = [duel_summary(r) for r in rows if r.status != "active"][:20]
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
        "dice_presets": [die.model_dump() for die in DICE_PRESETS],
        "dice_sets": [dice_set.model_dump() for dice_set in DICE_SETS],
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
    player_char_id: Optional[str] = None
    player_name = "You"
    player_portrait: Optional[str] = None
    if payload.player_character_id:
        player_char = await owned_character(db, payload.player_character_id, current_user)
        player_sheet = dict(player_char.sheet or {})
        player_char_id = player_char.id
        player_name = str(player_sheet.get("name") or "You")
        player_portrait = player_sheet.get("profile_image")
    character = await owned_character(db, payload.opponent_character_id, current_user)
    player_deck = await _resolve_deck_by_id(db, payload.player_deck_id, current_user)
    _validated_deck(player_deck, catalog, payload.variant, "Player deck")
    opponent_deck = await _resolve_opponent_deck(db, payload, character, current_user)
    _validated_deck(opponent_deck, catalog, payload.variant, "Opponent deck")

    try:
        dice = build_dice_bag(payload.dice)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    state = _RUNNER.start_match(
        player_deck,
        opponent_deck,
        catalog,
        variant=payload.variant,
        dice=dice,
        first_side=_draw_first_side(),
    )
    sheet = dict(character.sheet or {})
    speakers = deck_fighters([player_deck, opponent_deck], catalog)
    opening_line, state.fighter_lines = await asyncio.gather(
        generate_opponent_line(
            current_user,
            sheet,
            "opening",
            [e.text for e in state.log],
            player_name=player_name,
            seed=state.seed,
        ),
        prepare_fighter_remarks(db, current_user, speakers if payload.fighter_remarks else []),
    )
    append_log(state, "banter", opening_line, DuelSide.OPPONENT)
    logged = len(state.log)
    state = _play_opponent_turn(state, payload.skill, payload.style)
    add_fighter_remarks(state, logged)

    # Set after the model calls, so no write lock is held while they run.
    if payload.save_favorite_deck and payload.opponent_deck_mode != "random":
        character.favorite_deck_id = opponent_deck.id
    duel = CardDuel(
        id=str(uuid6.uuid7()),
        user_id=current_user.id,
        status="active",
        variant=payload.variant.value,
        player_character_id=player_char_id,
        player_name=player_name,
        player_portrait=player_portrait,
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
    return {
        **_duel_response(duel, state, opponent_voice=sheet_voice(sheet)),
        "fighter_remarks_failed": payload.fighter_remarks and not state.fighter_lines,
    }


@router.get("/{duel_id}")
async def get_duel(
    duel_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    duel = await owned_duel(db, duel_id, current_user)
    state = MatchState.model_validate(duel.state_json)
    await refresh_catalog_art(db, current_user, state)
    sheet = await _load_opponent_sheet(db, duel, current_user)
    return _duel_response(duel, state, opponent_voice=sheet_voice(sheet))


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

    logged = len(state.log)
    try:
        state = _RUNNER.apply_action(state, action)
    except RuleViolationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    state = _play_opponent_turn(state, AiSkill(duel.opponent_skill), AiStyle(duel.opponent_style))
    add_fighter_remarks(state, logged)
    should_banter = state.phase is TurnPhase.FINISHED or (
        state.round_number - state.last_banter_round >= 2 and action.kind == "end_turn"
    )
    sheet = await _load_opponent_sheet(db, duel, current_user)
    if should_banter:
        mood = duel_mood(
            state.players[DuelSide.PLAYER].vitality,
            state.players[DuelSide.OPPONENT].vitality,
            state.winner.value if state.winner else None,
        )
        line = await generate_opponent_line(
            current_user,
            sheet,
            mood,
            [e.text for e in state.log],
            player_name=duel.player_name,
            seed=state.seed + state.rng_step,
        )
        append_log(state, "banter", line, DuelSide.OPPONENT)
        state.last_banter_round = state.round_number

    await refresh_catalog_art(db, current_user, state)
    _sync_duel_status(duel, state)
    await db.commit()
    await db.refresh(duel)
    return _duel_response(duel, state, opponent_voice=sheet_voice(sheet))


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
        player_name=duel.player_name,
        seed=state.seed + len(state.log),
    )
    append_log(state, "banter", reply, DuelSide.OPPONENT)
    await refresh_catalog_art(db, current_user, state)
    duel.state_json = state.model_dump(mode="json")
    await db.commit()
    await db.refresh(duel)
    return _duel_response(duel, state, opponent_voice=sheet_voice(sheet))


@router.delete("/{duel_id}", status_code=204)
async def delete_duel(
    duel_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    duel = await owned_duel(db, duel_id, current_user)
    await db.delete(duel)
    await db.commit()
