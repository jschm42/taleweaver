"""Tests for Talewyrd deterministic AI levels, styles, and simulator."""

from __future__ import annotations

import pytest

from backend.engine.cards.ai import choose_action, run_opponent_turn
from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.models import AiSkill, AiStyle, DuelSide, RulesVariant, TurnPhase
from backend.engine.cards.runner import DuelRunner
from backend.engine.cards.simulator import run_round_robin, simulate_match


@pytest.mark.parametrize("skill", [AiSkill.NOVICE, AiSkill.ADEPT, AiSkill.MASTER])
@pytest.mark.parametrize("style", [AiStyle.CAUTIOUS, AiStyle.AGGRESSIVE, AiStyle.PLAYFUL])
def test_ai_completes_full_turns_without_illegal_moves(skill: AiSkill, style: AiStyle):
    # Arrange
    runner = DuelRunner()
    state = runner.start_match(
        STARTER_DECKS["STARTER_EMBER_QUICK"],
        STARTER_DECKS["STARTER_STARBOUND_QUICK"],
        BASE_SET_CARDS,
        variant=RulesVariant.QUICK,
        seed=17,
    )

    # Act
    action = choose_action(state, skill=skill, style=style, runner=runner)
    assert action in runner.legal_actions(state)
    after = run_opponent_turn(state, skill=skill, style=style, runner=runner)

    # Assert
    assert after.phase is TurnPhase.FINISHED or after.active_side is DuelSide.OPPONENT


def test_ai_vs_ai_match_and_round_robin_produce_valid_results():
    # Arrange & Act
    single = simulate_match(
        STARTER_DECKS["STARTER_EMBER_QUICK"],
        STARTER_DECKS["STARTER_BASTION_QUICK"],
        skill_a=AiSkill.ADEPT,
        skill_b=AiSkill.NOVICE,
        variant=RulesVariant.QUICK,
        seed=101,
    )
    summary = run_round_robin(games_per_pair=2, variant=RulesVariant.QUICK, skill=AiSkill.ADEPT)

    # Assert
    assert single.rounds >= 1
    assert single.winner in (DuelSide.PLAYER, DuelSide.OPPONENT, None)
    assert len(summary) == 5
    total_wins = sum(s.wins for s in summary)
    total_losses = sum(s.losses for s in summary)
    assert total_wins == total_losses
