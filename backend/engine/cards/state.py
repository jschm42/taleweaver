"""Serializable runtime match state, actions, and public projection for Talewyrd."""

from __future__ import annotations

from typing import Any, Literal, NamedTuple, Optional

from pydantic import BaseModel, Field

from backend.engine.cards.models import (
    MAX_DICE_BAG,
    NUM_PATHS,
    CardDefinition,
    DieDefinition,
    DuelSide,
    RulesVariant,
    TurnPhase,
)
from backend.engine.cards.temperament import Temperament


class RolledDie(BaseModel):
    """A single die rolled during the current turn."""

    die_id: str
    name: str
    sides: int
    raw_value: int | Literal["STAR"]
    is_star: bool = False
    resolved_value: Optional[int] = None
    assigned_to: Optional[str] = None
    bonus: int = 0

    def effective_value(self) -> int:
        if self.resolved_value is not None:
            return max(1, min(self.sides, self.resolved_value + self.bonus))
        if isinstance(self.raw_value, int):
            return max(1, min(self.sides, self.raw_value + self.bonus))
        return 0


class HitReduction(NamedTuple):
    """What is left of a hit on a fighter, and what took the rest."""

    amount: int
    blocked: int
    tough: int
    wall: int


class FighterInstance(BaseModel):
    """A fighter currently standing on one of a player's three paths."""

    uid: str
    card_id: str
    name: str
    path: int = Field(ge=0, le=NUM_PATHS - 1)
    might: int
    might_bonus: int = 0
    endurance: int
    max_endurance: int
    keywords: list[str] = Field(default_factory=list)
    played_on_round: int = 1
    attack_die_index: Optional[int] = None
    tough_used_round: int = 0
    echo_used: bool = False
    sacrifice_round: int = 0
    # The round in which the fighter last reacted, per trigger.
    reaction_rounds: dict[str, int] = Field(default_factory=dict)
    # Does not attack this turn; the next attack on it is weaker.
    blocking: bool = False


class SealInstance(BaseModel):
    """An active seal in play on a player's side."""

    uid: str
    card_id: str
    name: str
    remaining_turns: Optional[int] = None
    target_path: Optional[int] = None


def _empty_paths() -> list[Optional[FighterInstance]]:
    return [None, None, None]


class PlayerMatchState(BaseModel):
    """Full state of one side inside an active Talewyrd match."""

    deck_name: str
    vitality: int
    max_vitality: int
    ember: int = 0
    extra_rerolls: int = 0
    reroll_used: bool = False
    deck: list[str] = Field(default_factory=list)
    hand: list[str] = Field(default_factory=list)
    discard: list[str] = Field(default_factory=list)
    paths: list[Optional[FighterInstance]] = Field(default_factory=_empty_paths)
    seals: list[SealInstance] = Field(default_factory=list)
    dice_bag: list[DieDefinition] = Field(default_factory=list)
    rolled_dice: list[RolledDie] = Field(default_factory=list)


class DuelLogEntry(BaseModel):
    """One public event line shown in the match log."""

    round_number: int
    side: Optional[DuelSide] = None
    kind: str
    text: str
    meta: dict[str, Any] = Field(default_factory=dict)


class DuelAction(BaseModel):
    """A single player or AI decision during a match."""

    kind: Literal[
        "play_card",
        "assign_die_attack",
        "assign_die_ability",
        "sacrifice_dice",
        "trade_die_ember",
        "reroll_die",
        "block",
        "stop_block",
        "end_turn",
        "concede",
    ]
    hand_index: Optional[int] = None
    path: Optional[int] = None
    die_index: Optional[int] = None
    star_value: Optional[int] = None
    target_path: Optional[int] = Field(default=None, ge=0, lt=NUM_PATHS)
    fighter_uid: Optional[str] = None
    ability_index: Optional[int] = None
    dice: list[int] = Field(default_factory=list, max_length=MAX_DICE_BAG)
    # The own seal that makes room for a new one when all slots are taken.
    replace_uid: Optional[str] = None
    # The enemy seal to break.
    target_seal: Optional[str] = None
    # Only set in the list of legal moves: the side of ``target_path`` and every die that could pay.
    target_side: Optional[DuelSide] = None
    dice_options: list[int] = Field(default_factory=list, max_length=MAX_DICE_BAG)


class FighterLines(BaseModel):
    """What a fighter card says during the duel (see ``fighter_remarks``)."""

    played: str = ""
    attack: str = ""
    fall: str = ""
    voice: Optional[str] = None


class MatchState(BaseModel):
    """Complete deterministic state of a Talewyrd duel."""

    seed: int
    rng_step: int = 0
    next_uid: int = 1
    variant: RulesVariant = RulesVariant.STANDARD
    round_number: int = 1
    active_side: DuelSide = DuelSide.PLAYER
    first_side: DuelSide = DuelSide.PLAYER
    phase: TurnPhase = TurnPhase.MAIN
    winner: Optional[DuelSide] = None
    last_banter_round: int = 0
    players: dict[DuelSide, PlayerMatchState]
    card_catalog: dict[str, CardDefinition] = Field(default_factory=dict)
    log: list[DuelLogEntry] = Field(default_factory=list)
    # Unsaid lines never reach the client: they would give away the opponent's deck.
    fighter_lines: dict[str, FighterLines] = Field(default_factory=dict)
    said_fighter_lines: list[str] = Field(default_factory=list)
    # Set when the opponent plays in character (see ``character_play``).
    temperament: Optional[Temperament] = None

    def fork(self) -> MatchState:
        """An independent copy to play on; cards and past events never change and are shared.

        The AI tries out hundreds of moves per turn, so copying those as well would be slow.
        """
        copy = self.model_copy(update={"card_catalog": {}, "log": [], "fighter_lines": {}})
        copy = copy.model_copy(deep=True)
        copy.card_catalog = self.card_catalog
        copy.log = list(self.log)
        copy.fighter_lines = self.fighter_lines
        return copy


def _public_side_view(
    pstate: PlayerMatchState,
    catalog: dict[str, CardDefinition],
    *,
    reveal_hand: bool,
) -> dict[str, Any]:
    hand_cards = (
        [catalog[cid].model_dump() for cid in pstate.hand if cid in catalog] if reveal_hand else []
    )
    return {
        "deck_name": pstate.deck_name,
        "vitality": pstate.vitality,
        "max_vitality": pstate.max_vitality,
        "ember": pstate.ember,
        "reroll_used": pstate.reroll_used,
        "extra_rerolls": pstate.extra_rerolls,
        "deck_count": len(pstate.deck),
        "hand_count": len(pstate.hand),
        "discard_count": len(pstate.discard),
        "discard": list(pstate.discard),
        "hand": hand_cards,
        "paths": [fighter.model_dump() if fighter else None for fighter in pstate.paths],
        "seals": [seal.model_dump() for seal in pstate.seals],
        "dice_bag": [die.model_dump() for die in pstate.dice_bag],
        "rolled_dice": [die.model_dump() for die in pstate.rolled_dice],
    }


def public_match_view(
    state: MatchState,
    viewer: DuelSide = DuelSide.PLAYER,
) -> dict[str, Any]:
    """Project a match state into a client-safe view that hides the opponent's hand."""
    opponent_side = viewer.other()
    return {
        "variant": state.variant.value,
        "round_number": state.round_number,
        "active_side": state.active_side.value,
        "phase": state.phase.value,
        "winner": state.winner.value if state.winner else None,
        "you": _public_side_view(state.players[viewer], state.card_catalog, reveal_hand=True),
        "opponent": _public_side_view(
            state.players[opponent_side], state.card_catalog, reveal_hand=False
        ),
        "card_catalog": {cid: card.model_dump() for cid, card in state.card_catalog.items()},
        "log": [entry.model_dump() for entry in state.log],
    }
