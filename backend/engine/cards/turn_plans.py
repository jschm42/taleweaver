"""Whole turns the AI could play, each with another aim, for a character to choose from."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from backend.engine.cards.ai import run_opponent_turn, score_state
from backend.engine.cards.models import AiSkill
from backend.engine.cards.runner import DuelRunner
from backend.engine.cards.state import MatchState
from backend.engine.cards.temperament import Weights

# How much worse than the AI's own turn a plan may be; a point of Vitality is worth about 2.
_TOLERANCE: Final[dict[AiSkill, float]] = {
    AiSkill.NOVICE: 14.0,
    AiSkill.ADEPT: 8.0,
    AiSkill.MASTER: 4.0,
}
_AIMS: Final[dict[str, Weights]] = {
    "Strike at the rival, whatever it costs": {
        "opp_vit": 2.0,
        "my_vit": 0.6,
        "my_endurance": 0.5,
        "opp_might": 0.6,
    },
    "Protect yourself and your fighters": {
        "my_vit": 1.5,
        "my_endurance": 1.8,
        "my_might": 1.2,
        "opp_vit": 0.6,
    },
    "Hunt down the rival's fighters": {"opp_might": 2.0, "opp_endurance": 2.0, "opp_vit": 0.5},
    "Hold back and prepare": {"hand": 2.0, "seals": 2.0, "my_might": 1.3, "opp_vit": 0.6},
}


@dataclass(frozen=True)
class TurnPlan:
    """A finished turn: its aim, its public events and the match after it."""

    aim: str
    events: tuple[str, ...]
    outcome: MatchState


def _turn_events(before: MatchState, after: MatchState) -> tuple[str, ...]:
    events: list[str] = []
    for entry in after.log[len(before.log) :]:
        if entry.kind == "turn_start":
            break
        events.append(entry.text)
    return tuple(events)


def build_plans(
    state: MatchState, skill: AiSkill, weights: Weights, runner: DuelRunner | None = None
) -> list[TurnPlan]:
    """The AI's own turn first, then different ones that are not much worse for this skill."""
    engine = runner or DuelRunner()
    side = state.active_side

    def play(aim: str, aim_weights: Weights) -> TurnPlan:
        outcome = run_opponent_turn(state, skill=skill, weights=aim_weights, runner=engine)
        return TurnPlan(aim, _turn_events(state, outcome), outcome)

    own = play("Follow your instinct", weights)
    least = score_state(own.outcome, side, weights) - _TOLERANCE[skill]
    plans = [own]
    for aim, factors in _AIMS.items():
        plan = play(aim, {key: value * factors.get(key, 1.0) for key, value in weights.items()})
        is_new = all(plan.events != known.events for known in plans)
        if is_new and score_state(plan.outcome, side, weights) >= least:
            plans.append(plan)
    return plans
