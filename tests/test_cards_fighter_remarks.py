"""AI remarks of fighter cards and the shared dice of a duel."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.dice_sets import DICE_SETS, build_dice_bag
from backend.engine.cards.fighter_remarks import (
    FighterLinesDraft,
    FighterRemarksDraft,
    add_fighter_remarks,
    deck_fighters,
    prepare_fighter_remarks,
)
from backend.engine.cards.models import (
    OPENING_HAND_SIZE,
    SECOND_SIDE_CARDS,
    SECOND_SIDE_EMBER,
    CardKind,
    DuelSide,
)
from backend.engine.cards.runner import DuelRunner
from backend.engine.cards.state import (
    DuelAction,
    DuelLogEntry,
    FighterLines,
    MatchState,
    public_match_view,
)

SMALL_LLM = "backend.engine.cards.fighter_remarks.small_banter_llm"
VOICES = "backend.engine.cards.fighter_remarks.resolve_voice_setup"


def _match(**kwargs) -> MatchState:
    deck = STARTER_DECKS["STARTER_EMBER_QUICK"]
    other = STARTER_DECKS["STARTER_BASTION_QUICK"]
    return DuelRunner().start_match(
        deck, other, BASE_SET_CARDS, variant=deck.variant, seed=3, **kwargs
    )


def _play(uid: str, card_id: str, path: int) -> DuelLogEntry:
    meta = {"card_kind": "FIGHTER", "uid": uid, "card_id": card_id, "path": path}
    return DuelLogEntry(round_number=1, side=DuelSide.PLAYER, kind="play", text="plays", meta=meta)


def _attack(uid: str, path: int) -> DuelLogEntry:
    meta = {"attacker_uid": uid, "attacker_path": path}
    return DuelLogEntry(round_number=1, side=DuelSide.PLAYER, kind="attack", text="hits", meta=meta)


def _lines(name: str) -> FighterLines:
    return FighterLines(
        played=f"[proud] {name} in", attack=f"[angry] {name} hits", fall=f"[sad] {name} out"
    )


def test_remarks_join_their_events_once_and_stay_rare_in_combat():
    # Arrange
    state = _match()
    first, second = deck_fighters([STARTER_DECKS["STARTER_EMBER_QUICK"]], BASE_SET_CARDS)[:2]
    state.fighter_lines = {first.id: _lines("A"), second.id: _lines("B")}
    start = len(state.log)
    state.log += [_play("f1", first.id, 0), _play("f2", second.id, 1)]
    state.log += [_attack("f1", 0), _attack("f2", 1)]

    # Act
    add_fighter_remarks(state, start, chance=1)

    # Assert: greetings follow the card, the one battle cry of the turn comes before its strike
    said = [(entry.kind, entry.text) for entry in state.log[start:]]
    assert said == [
        ("play", "plays"),
        ("fighter_remark", "[proud] A in"),
        ("play", "plays"),
        ("fighter_remark", "[proud] B in"),
        ("fighter_remark", "[angry] A hits"),
        ("attack", "hits"),
        ("attack", "hits"),
    ]
    assert state.log[start + 1].meta["name"] == first.name

    # Act: the same events again, a turn later
    start = len(state.log)
    state.log += [_play("f3", first.id, 2), _attack("f1", 0), _attack("f2", 1)]
    add_fighter_remarks(state, start, chance=1)

    # Assert: no line is repeated, the silent fighter gets its turn
    remarks = [entry.text for entry in state.log[start:] if entry.kind == "fighter_remark"]
    assert remarks == ["[angry] B hits"]


def test_fighters_speak_up_in_about_a_third_of_their_moments():
    # Arrange
    fighter = deck_fighters([STARTER_DECKS["STARTER_EMBER_QUICK"]], BASE_SET_CARDS)[0]
    state = _match()
    state.fighter_lines = {fighter.id: _lines("A")}
    said = 0

    # Act
    for _ in range(1000):
        state.said_fighter_lines = []
        start = len(state.log)
        state.log.append(_play("f1", fighter.id, 0))
        add_fighter_remarks(state, start)
        said += len(state.log) - start - 1
        del state.log[start:]

    # Assert
    assert 300 <= said <= 400


def test_the_second_side_is_compensated():
    for first in DuelSide:
        state = _match(first_side=first)
        second = first.other()

        # The first side has drawn for its turn already.
        assert len(state.players[first].hand) == OPENING_HAND_SIZE + 1
        assert (
            len(state.players[second].hand) == OPENING_HAND_SIZE + SECOND_SIDE_CARDS[state.variant]
        )
        assert (state.active_side, state.players[first].ember) == (first, 1)

        runner = DuelRunner()
        state = runner.apply_action(state, DuelAction(kind="end_turn"))
        assert (state.round_number, state.players[second].ember) == (1, 1 + SECOND_SIDE_EMBER)

        state = runner.apply_action(state, DuelAction(kind="end_turn"))
        assert (state.round_number, state.players[first].ember) == (2, 2)


def test_unsaid_lines_are_hidden_from_the_client():
    state = _match()
    state.fighter_lines = {"EMBER_HOUND": _lines("Secret")}

    assert "Secret" not in str(public_match_view(state))


@pytest.mark.asyncio
async def test_one_call_writes_lines_and_casts_voices():
    # Arrange
    fighters = deck_fighters(STARTER_DECKS.values(), BASE_SET_CARDS)
    assert all(card.kind is CardKind.FIGHTER for card in fighters)
    draft = FighterRemarksDraft(
        fighters=[
            FighterLinesDraft(number=1, played="<growls> Mine!", attack='"Bite!"', fall="Cold..."),
            FighterLinesDraft(number=999, played="x", attack="x", fall="x"),
        ]
    )
    llm = MagicMock(aexecute_complex_task=AsyncMock(return_value=draft))
    voices = [{"id": "v1", "name": "V", "gender": None}]
    setup = MagicMock(voices=voices, reserved=())

    # Act
    with (
        patch(SMALL_LLM, return_value=(llm, "small")),
        patch(VOICES, new=AsyncMock(return_value=setup)),
    ):
        lines = await prepare_fighter_remarks(MagicMock(), MagicMock(tts_settings={}), fighters)

    # Assert
    assert llm.aexecute_complex_task.await_count == 1
    assert list(lines) == [fighters[0].id]
    written = lines[fighters[0].id]
    assert (written.played, written.attack) == ("[growls] Mine!", "Bite!")
    assert written.voice == "v1"


@pytest.mark.asyncio
async def test_a_failed_call_leaves_the_duel_without_remarks():
    fighters = deck_fighters([STARTER_DECKS["STARTER_EMBER_QUICK"]], BASE_SET_CARDS)
    llm = MagicMock(aexecute_complex_task=AsyncMock(side_effect=RuntimeError("down")))
    setup = MagicMock(voices=[], reserved=())

    with (
        patch(SMALL_LLM, return_value=(llm, "small")),
        patch(VOICES, new=AsyncMock(return_value=setup)),
    ):
        assert await prepare_fighter_remarks(MagicMock(), MagicMock(), fighters) == {}


def test_both_sides_roll_the_dice_of_the_duel():
    state = _match(dice=build_dice_bag(["WEIGHTED_D6", "STD_D6", "STD_D6", "STAR_D6"]))

    bags = [[die.model_dump() for die in side.dice_bag] for side in state.players.values()]
    assert bags[0] == bags[1]
    assert bags[0][0]["name"] == "Weighted d6"
    assert [die["sides"] for die in bags[0]] == [6, 6, 6, 6]
    assert len({die["id"] for die in bags[0]}) == 4
    assert all(build_dice_bag(dice_set.dice) for dice_set in DICE_SETS)
    with pytest.raises(ValueError, match="3 to 5"):
        build_dice_bag(["STD_D6"])
    with pytest.raises(ValueError, match="Unknown dice"):
        build_dice_bag(["STD_D6", "STD_D6", "CHEAT"])
