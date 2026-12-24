"""Fighters that meet: strike back, Ranged, Soaring and Skywatch."""

from __future__ import annotations

import pytest

from backend.engine.cards.ai import choose_action
from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.models import AiSkill, AiStyle, DuelSide, RulesVariant
from backend.engine.cards.runner import DuelRunner
from backend.engine.cards.state import DuelAction, FighterInstance, MatchState, RolledDie

ME, RIVAL = DuelSide.PLAYER, DuelSide.OPPONENT


def _fighter(uid: str, might: int, endurance: int, *keywords: str, **fields) -> FighterInstance:
    values = {
        "uid": uid,
        "card_id": "ASH_SCOUT",
        "name": uid,
        "path": 0,
        "might": might,
        "endurance": endurance,
        "max_endurance": endurance,
        "played_on_round": 1,
        "keywords": list(keywords),
    }
    return FighterInstance(**{**values, **fields})


def _board(mine: FighterInstance, *rivals: FighterInstance) -> MatchState:
    deck = STARTER_DECKS["STARTER_EMBER_QUICK"]
    state = DuelRunner().start_match(
        deck, deck, dict(BASE_SET_CARDS), variant=RulesVariant.QUICK, seed=5, first_side=ME
    )
    state.round_number = 3
    state.players[ME].rolled_dice = []
    for side, fighters in ((ME, [mine]), (RIVAL, rivals)):
        state.players[side].hand = []
        state.players[side].paths = [None, None, None]
        for fighter in fighters:
            state.players[side].paths[fighter.path] = fighter
    return state


def _end_turn(state: MatchState) -> MatchState:
    return DuelRunner().apply_action(state, DuelAction(kind="end_turn"))


def _endurance(state: MatchState, side: DuelSide, path: int = 0) -> int | None:
    fighter = state.players[side].paths[path]
    return fighter.endurance if fighter else None


@pytest.mark.parametrize(
    ("mine", "rival", "left"),
    [
        ((2, 5), (3, 5), (2, 3)),
        ((5, 5), (3, 5), (2, None)),
        ((2, 3), (3, 5), (None, 3)),
        ((5, 3), (3, 5), (None, None)),
    ],
    ids=["both stand", "the target falls", "the attacker falls", "both fall"],
)
def test_fighters_that_meet_hurt_each_other(mine, rival, left):
    state = _end_turn(_board(_fighter("mine", *mine), _fighter("rival", *rival)))

    assert (_endurance(state, ME), _endurance(state, RIVAL)) == left


def test_both_take_their_damage_before_anyone_falls():
    state = _end_turn(_board(_fighter("mine", 5, 3), _fighter("rival", 3, 5)))

    kinds = [entry.kind for entry in state.log if entry.kind in ("attack", "damage", "fall")]
    assert kinds == ["attack", "damage", "damage", "fall", "fall"]


def test_the_attack_die_does_not_help_the_strike_back_and_tough_softens_it():
    mine = _fighter("mine", 1, 5, "TOUGH:1", attack_die_index=0)
    state = _board(mine, _fighter("rival", 3, 9, might_bonus=1))
    state.players[ME].rolled_dice = [
        RolledDie(die_id="d", name="die", sides=6, raw_value=6, resolved_value=6)
    ]

    state = _end_turn(state)

    assert (_endurance(state, ME), _endurance(state, RIVAL)) == (2, 6)


def test_a_zero_might_fighter_hits_for_its_die_and_the_log_names_the_die():
    imp = _fighter("imp", 0, 2, attack_die_index=0)
    state = _board(imp)
    state.players[ME].rolled_dice = [
        RolledDie(die_id="d", name="die", sides=6, raw_value=1, resolved_value=1)
    ]
    vitality = state.players[RIVAL].vitality

    state = _end_turn(state)

    assert state.players[RIVAL].vitality == vitality - 1
    attacks = [entry.text for entry in state.log if entry.kind == "attack"]
    assert attacks == ["imp strikes opponent Vitality for 1 (0 Might + 1 die)."]


def test_assigning_a_die_to_an_attack_names_the_damage_it_will_add():
    state = _board(_fighter("imp", 0, 2))
    state.players[ME].rolled_dice = [
        RolledDie(die_id="d", name="die", sides=6, raw_value=2, resolved_value=2)
    ]

    state = DuelRunner().apply_action(
        state, DuelAction(kind="assign_die_attack", die_index=0, path=0)
    )

    assigned = [entry.text for entry in state.log if entry.kind == "assign"]
    assert assigned == ["Assigns die (2) to imp to attack (+1 damage)."]


def test_a_high_attack_die_shows_its_two_damage_in_the_log():
    state = _board(_fighter("imp", 0, 2, attack_die_index=0))
    state.players[ME].rolled_dice = [
        RolledDie(die_id="d", name="die", sides=6, raw_value=5, resolved_value=5)
    ]

    state = _end_turn(state)

    attacks = [entry.text for entry in state.log if entry.kind == "attack"]
    assert attacks == ["imp strikes opponent Vitality for 2 (0 Might + 2 die)."]


def test_an_attack_without_a_die_needs_no_breakdown_in_the_log():
    state = _end_turn(_board(_fighter("imp", 2, 2)))

    attacks = [entry.text for entry in state.log if entry.kind == "attack"]
    assert attacks == ["imp strikes opponent Vitality for 2."]


def test_the_log_names_the_die_when_a_fighter_or_a_warden_is_hit():
    armed = _fighter("mine", 1, 5, attack_die_index=0)
    plain = _board(armed, _fighter("rival", 0, 5))
    interceptor = _board(armed, _fighter("warden", 0, 5, "WARDEN", path=1))
    for state in (plain, interceptor):
        state.players[ME].rolled_dice = [
            RolledDie(die_id="d", name="die", sides=6, raw_value=1, resolved_value=1)
        ]

    hits = [_end_turn(plain), _end_turn(interceptor)]

    attacks = [[entry.text for entry in state.log if entry.kind == "attack"] for state in hits]
    assert attacks == [
        ["mine attacks path 1 for 2 (1 Might + 1 die)."],
        ["mine strikes the intercepting Warden for 2 (1 Might + 1 die)."],
    ]


def test_a_blocking_fighter_strikes_back_too():
    state = _end_turn(_board(_fighter("mine", 3, 5), _fighter("rival", 2, 5, blocking=True)))

    assert (_endurance(state, ME), _endurance(state, RIVAL)) == (3, 4)


def test_ranged_attacks_are_not_struck_back_but_thorns_still_hurt():
    plain = _end_turn(_board(_fighter("mine", 2, 5, "RANGED"), _fighter("rival", 3, 5)))
    thorny = _end_turn(
        _board(_fighter("mine", 2, 5, "RANGED"), _fighter("rival", 3, 5, "THORNS:1"))
    )

    assert (_endurance(plain, ME), _endurance(plain, RIVAL)) == (5, 3)
    assert _endurance(thorny, ME) == 4


def test_a_ranged_fighter_strikes_back_when_attacked():
    state = _end_turn(_board(_fighter("mine", 2, 5), _fighter("rival", 3, 5, "RANGED")))

    assert _endurance(state, ME) == 2


@pytest.mark.parametrize(
    ("keywords", "stopped"), [([], False), (["SOARING"], True), (["SKYWATCH"], True)]
)
def test_only_the_sky_stops_a_soaring_fighter(keywords, stopped):
    state = _board(_fighter("mine", 2, 5, "SOARING"), _fighter("rival", 1, 5, *keywords))
    vitality = state.players[RIVAL].vitality

    state = _end_turn(state)

    assert (_endurance(state, ME), _endurance(state, RIVAL)) == ((4, 3) if stopped else (5, 5))
    assert state.players[RIVAL].vitality == vitality - (0 if stopped else 2)


@pytest.mark.parametrize(("extra", "caught"), [([], False), (["SKYWATCH"], True)])
def test_a_warden_catches_a_soaring_fighter_only_with_skywatch(extra, caught):
    rivals = _fighter("plain", 1, 5), _fighter("warden", 1, 5, "WARDEN", *extra, path=1)

    state = _end_turn(_board(_fighter("mine", 2, 5, "SOARING"), *rivals))

    assert _endurance(state, RIVAL, 0) == 5
    assert _endurance(state, RIVAL, 1) == (3 if caught else 5)


def test_the_ai_holds_back_a_fighter_that_would_fall_for_nothing():
    state = _board(_fighter("mine", 1, 2), _fighter("rival", 3, 9))
    state.players[ME].ember = 0

    assert choose_action(state, AiSkill.ADEPT, AiStyle.PLAYFUL).kind == "block"
