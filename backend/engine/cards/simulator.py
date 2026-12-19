"""AI-vs-AI match simulator for Talewyrd balancing."""

from __future__ import annotations

from dataclasses import dataclass

from backend.engine.cards.ai import run_opponent_turn
from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.models import (
    AiSkill,
    AiStyle,
    CardDefinition,
    DeckDefinition,
    DuelSide,
    RulesVariant,
    TurnPhase,
)
from backend.engine.cards.runner import DuelRunner

MAX_SIM_ROUNDS = 40


@dataclass(frozen=True)
class SimulationResult:
    winner: DuelSide | None
    rounds: int
    player_vitality: int
    opponent_vitality: int


@dataclass(frozen=True)
class DeckStatsSummary:
    deck_id: str
    deck_name: str
    wins: int
    losses: int
    draws: int
    avg_rounds: float

    @property
    def win_rate(self) -> float:
        total = self.wins + self.losses + self.draws
        return self.wins / total if total else 0.0


def simulate_match(
    player_deck: DeckDefinition,
    opponent_deck: DeckDefinition,
    *,
    skill_a: AiSkill = AiSkill.ADEPT,
    skill_b: AiSkill = AiSkill.ADEPT,
    style_a: AiStyle = AiStyle.AGGRESSIVE,
    style_b: AiStyle = AiStyle.CAUTIOUS,
    variant: RulesVariant = RulesVariant.QUICK,
    seed: int = 42,
    catalog: dict[str, CardDefinition] | None = None,
) -> SimulationResult:
    """Run one complete AI-vs-AI match; ``catalog`` is needed for cards outside the base set."""
    runner = DuelRunner()
    state = runner.start_match(
        player_deck, opponent_deck, catalog or BASE_SET_CARDS, variant=variant, seed=seed
    )
    for _ in range(MAX_SIM_ROUNDS * 2):
        if state.phase is TurnPhase.FINISHED or state.round_number > MAX_SIM_ROUNDS:
            break
        if state.active_side is DuelSide.PLAYER:
            state = run_opponent_turn(state, skill=skill_a, style=style_a, runner=runner)
        else:
            state = run_opponent_turn(state, skill=skill_b, style=style_b, runner=runner)
    return SimulationResult(
        winner=state.winner,
        rounds=state.round_number,
        player_vitality=state.players[DuelSide.PLAYER].vitality,
        opponent_vitality=state.players[DuelSide.OPPONENT].vitality,
    )


def run_round_robin(
    games_per_pair: int = 8,
    variant: RulesVariant = RulesVariant.QUICK,
    skill: AiSkill = AiSkill.ADEPT,
) -> list[DeckStatsSummary]:
    """Run every pair of starter decks for ``variant`` and return per-deck stats."""
    decks = [d for d in STARTER_DECKS.values() if d.variant is variant]
    wins = {d.id: 0 for d in decks}
    losses = {d.id: 0 for d in decks}
    draws = {d.id: 0 for d in decks}
    rounds_sum = {d.id: 0 for d in decks}
    games_count = {d.id: 0 for d in decks}

    for i, deck_a in enumerate(decks):
        for j, deck_b in enumerate(decks):
            if i == j:
                continue
            style_a = AiStyle(deck_a.style) if deck_a.style else AiStyle.AGGRESSIVE
            style_b = AiStyle(deck_b.style) if deck_b.style else AiStyle.CAUTIOUS
            for g in range(games_per_pair):
                seed = i * 10000 + j * 1000 + g
                res = simulate_match(
                    deck_a,
                    deck_b,
                    skill_a=skill,
                    skill_b=skill,
                    style_a=style_a,
                    style_b=style_b,
                    variant=variant,
                    seed=seed,
                )
                rounds_sum[deck_a.id] += res.rounds
                rounds_sum[deck_b.id] += res.rounds
                games_count[deck_a.id] += 1
                games_count[deck_b.id] += 1
                if res.winner is DuelSide.PLAYER:
                    wins[deck_a.id] += 1
                    losses[deck_b.id] += 1
                elif res.winner is DuelSide.OPPONENT:
                    wins[deck_b.id] += 1
                    losses[deck_a.id] += 1
                else:
                    draws[deck_a.id] += 1
                    draws[deck_b.id] += 1

    return [
        DeckStatsSummary(
            deck_id=d.id,
            deck_name=d.name,
            wins=wins[d.id],
            losses=losses[d.id],
            draws=draws[d.id],
            avg_rounds=round(rounds_sum[d.id] / max(1, games_count[d.id]), 2),
        )
        for d in decks
    ]
