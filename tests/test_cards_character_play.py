"""The opponent plays in character: temperament, turn plans and the model's choice."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.engine.cards.ai import STYLE_WEIGHTS, run_opponent_turn
from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.character_play import (
    TurnChoice,
    play_opponent_turn,
    read_temperament,
)
from backend.engine.cards.models import AiSkill, AiStyle, DuelSide
from backend.engine.cards.runner import DuelRunner
from backend.engine.cards.state import MatchState, public_match_view
from backend.engine.cards.temperament import Temperament, shift_weights
from backend.engine.cards.turn_plans import build_plans

SMALL_LLM = "backend.engine.cards.character_play.small_banter_llm"
SHEET = {"name": "Mira Vex", "character": "Hot-tempered duelist"}
BOLD = STYLE_WEIGHTS[AiStyle.AGGRESSIVE]


def _opponent_turn() -> MatchState:
    """A match in the middle of things, with several sensible turns for the opponent."""
    runner = DuelRunner()
    deck = STARTER_DECKS["STARTER_EMBER_QUICK"]
    state = runner.start_match(
        deck,
        STARTER_DECKS["STARTER_BASTION_QUICK"],
        BASE_SET_CARDS,
        variant=deck.variant,
        seed=3,
        first_side=DuelSide.PLAYER,
    )
    for _ in range(12):
        is_due = state.active_side is DuelSide.OPPONENT and state.round_number >= 2
        if is_due and len(build_plans(state, AiSkill.NOVICE, BOLD, runner)) > 1:
            state.temperament = Temperament(boldness=2, creed="Strikes first.")
            return state
        state = run_opponent_turn(state, runner=runner)
    raise AssertionError("no turn with a choice")


def _llm(**kwargs) -> MagicMock:
    return MagicMock(aexecute_complex_task=AsyncMock(**kwargs))


async def _play(state: MatchState, llm: MagicMock | None) -> MatchState:
    info = (llm, "small") if llm else None
    with patch(SMALL_LLM, return_value=info):
        return await play_opponent_turn(
            state, AiSkill.NOVICE, AiStyle.AGGRESSIVE, MagicMock(tts_settings={}), SHEET, "Ada"
        )


def _plans(state: MatchState):
    assert state.temperament is not None
    return build_plans(state, AiSkill.NOVICE, shift_weights(BOLD, state.temperament))


def test_traits_shift_the_weights_within_their_range():
    calm = shift_weights(BOLD, Temperament())
    bold = shift_weights(BOLD, Temperament(boldness=2))
    absurd = shift_weights(BOLD, Temperament(boldness=99))

    assert calm == BOLD
    assert bold["opp_vit"] > BOLD["opp_vit"] and bold["my_vit"] < BOLD["my_vit"]
    assert absurd == bold


def test_plans_start_with_the_ais_own_turn_and_differ():
    state = _opponent_turn()
    before = state.model_dump()

    plans = build_plans(state, AiSkill.NOVICE, BOLD)

    own = run_opponent_turn(state, skill=AiSkill.NOVICE, style=AiStyle.AGGRESSIVE)
    assert plans[0].outcome == own
    assert len({plan.events for plan in plans}) == len(plans) > 1
    assert not any("Player's turn" in event for plan in plans for event in plan.events)
    assert state.model_dump() == before


@pytest.mark.asyncio
async def test_the_character_picks_a_turn_and_speaks_before_it():
    # Arrange
    state = _opponent_turn()
    chosen = _plans(state)[1].outcome
    llm = _llm(return_value=TurnChoice(plan=2, line='<Laughs> "Too slow!"'))

    # Act
    after = await _play(state, llm)

    # Assert
    spoken = after.log[len(state.log)]
    assert (spoken.kind, spoken.text) == ("banter", '[laughs] "Too slow!"'.replace('"', ""))
    assert after.last_banter_round == after.round_number
    assert after.players == chosen.players
    assert [e.text for e in after.log if e is not spoken] == [e.text for e in chosen.log]


@pytest.mark.asyncio
async def test_the_model_never_learns_the_players_hand():
    state = _opponent_turn()
    player = state.players[DuelSide.PLAYER]
    card = BASE_SET_CARDS["EMBER_HOUND"].model_copy(update={"id": "SECRET", "name": "Secret Card"})
    state.card_catalog = {**state.card_catalog, "SECRET": card}
    player.hand = ["SECRET"]
    llm = _llm(return_value=TurnChoice(plan=1, line=""))

    await _play(state, llm)

    assert "Secret Card" not in str(llm.aexecute_complex_task.await_args)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "llm",
    [
        None,
        _llm(side_effect=RuntimeError("down")),
        _llm(return_value=TurnChoice(plan=99, line="Ha!")),
    ],
)
async def test_without_a_usable_answer_the_ai_plays_its_own_turn(llm):
    state = _opponent_turn()

    after = await _play(state, llm)

    assert after == _plans(state)[0].outcome


@pytest.mark.asyncio
async def test_a_line_that_comes_too_soon_is_left_out():
    state = _opponent_turn()
    state.last_banter_round = state.round_number

    after = await _play(state, _llm(return_value=TurnChoice(plan=1, line="Again!")))

    assert "Again!" not in [entry.text for entry in after.log]


@pytest.mark.asyncio
async def test_without_the_option_no_model_is_asked():
    state = _opponent_turn()
    state.temperament = None
    llm = _llm()

    after = await _play(state, llm)

    llm.aexecute_complex_task.assert_not_awaited()
    assert after == run_opponent_turn(state, skill=AiSkill.NOVICE, style=AiStyle.AGGRESSIVE)


@pytest.mark.asyncio
async def test_the_temperament_is_read_from_the_sheet_and_stays_on_the_server():
    llm = _llm(return_value=Temperament(boldness=2, creed="Never yields."))
    with patch(SMALL_LLM, return_value=(llm, "small")):
        temperament = await read_temperament(MagicMock(), SHEET)
        assert await read_temperament(MagicMock(), {}) is None
    with patch(SMALL_LLM, return_value=(_llm(side_effect=RuntimeError("down")), "small")):
        assert await read_temperament(MagicMock(), SHEET) is None

    assert "Hot-tempered duelist" in str(llm.aexecute_complex_task.await_args)
    state = _opponent_turn()
    state.temperament = temperament
    assert MatchState.model_validate(state.model_dump(mode="json")).temperament == temperament
    assert "Never yields" not in str(public_match_view(state))
