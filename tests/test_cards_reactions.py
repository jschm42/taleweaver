"""Abilities that fire when a fighter survives damage or is healed."""

from __future__ import annotations

import pytest

from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.card_lint import dead_ability_reason
from backend.engine.cards.effects import damage_fighter, execute_ability
from backend.engine.cards.models import (
    AbilityBlock,
    CardDefinition,
    CardKind,
    DuelSide,
    RulesVariant,
    TurnPhase,
)
from backend.engine.cards.runner import DuelRunner
from backend.engine.cards.state import DuelAction, FighterInstance, MatchState

ME, RIVAL = DuelSide.PLAYER, DuelSide.OPPONENT


def _fighter(card_id: str, path: int = 0, **fields) -> FighterInstance:
    values = {
        "uid": f"{card_id}_{path}",
        "card_id": card_id,
        "name": card_id,
        "path": path,
        "might": 1,
        "endurance": 5,
        "max_endurance": 9,
        "played_on_round": 1,
    }
    return FighterInstance(**{**values, **fields})


def _board(mine: list[FighterInstance], rivals: list[FighterInstance] = ()) -> MatchState:
    """The player's third turn with empty hands and no dice."""
    deck = STARTER_DECKS["STARTER_EMBER_QUICK"]
    state = DuelRunner().start_match(
        deck, deck, dict(BASE_SET_CARDS), variant=RulesVariant.QUICK, seed=5, first_side=ME
    )
    state.card_catalog = dict(BASE_SET_CARDS)
    state.round_number = 3
    for side, fighters in ((ME, mine), (RIVAL, rivals)):
        state.players[side].hand = []
        state.players[side].rolled_dice = []
        state.players[side].paths = [None, None, None]
        for fighter in fighters:
            state.players[side].paths[fighter.path] = fighter
    return state


def _block(trigger: str, effect: str, target: str, amount: int = 1) -> AbilityBlock:
    return AbilityBlock(trigger=trigger, effect=effect, target=target, amount=amount)


def _own_card(state: MatchState, card_id: str, *abilities: AbilityBlock) -> None:
    state.card_catalog[card_id] = CardDefinition(
        id=card_id,
        name=card_id,
        kind=CardKind.FIGHTER,
        cost=1,
        might=1,
        endurance=5,
        abilities=list(abilities),
    )


def _heal_all(state: MatchState, amount: int = 2) -> None:
    execute_ability(state, ME, _block("ON_PLAY", "HEAL", "ALL_ALLY_FIGHTERS", amount))


def test_damage_makes_the_veteran_stronger_once_per_round():
    veteran = _fighter("SCARRED_VETERAN")
    state = _board([veteran])

    damage_fighter(state, ME, 0, 1)
    damage_fighter(state, ME, 0, 1)
    assert veteran.might_bonus == 1

    state.round_number += 1
    damage_fighter(state, ME, 0, 1)
    assert veteran.might_bonus == 2


@pytest.mark.parametrize(
    ("fields", "damage"),
    [({"keywords": ["TOUGH:2"]}, 2), ({"endurance": 1}, 3)],
    ids=["nothing gets through", "it falls"],
)
def test_no_reaction_without_damage_or_without_the_fighter(fields, damage):
    veteran = _fighter("SCARRED_VETERAN", **fields)
    state = _board([veteran])

    damage_fighter(state, ME, 0, damage)

    assert veteran.might_bonus == 0


def test_an_attack_wakes_the_hornets():
    state = _board(
        [_fighter("ASH_SCOUT", 0, might=2), _fighter("ASH_SCOUT", 1, might=0)],
        [_fighter("HORNET_HERMIT", 0)],
    )

    state = DuelRunner().apply_action(state, DuelAction(kind="end_turn"))

    # The hermit strikes back at its attacker before it stings everybody.
    assert [f.endurance for f in state.players[ME].paths if f] == [3, 4]
    assert state.players[RIVAL].paths[0].endurance == 3


def test_two_hermits_do_not_sting_each_other_forever():
    mine, rival = _fighter("HORNET_HERMIT"), _fighter("HORNET_HERMIT")
    state = _board([mine], [rival])

    damage_fighter(state, ME, 0, 1)

    # Hit, sting back, sting again; then both have reacted this round.
    assert (mine.endurance, rival.endurance) == (3, 4)


def test_only_regained_endurance_counts_as_healing():
    novice = _fighter("CHOIR_NOVICE", endurance=9)
    state = _board([novice])
    logged = len(state.log)

    _heal_all(state)
    assert (state.players[ME].hand, len(state.log)) == ([], logged)

    novice.endurance = 8
    _heal_all(state)
    assert novice.endurance == 9
    assert len(state.players[ME].hand) == 1
    assert next(e for e in reversed(state.log) if e.kind == "heal").meta["amount"] == 1


def test_the_abbess_strengthens_everybody_once():
    fighters = [_fighter("SUNLIT_ABBESS", 0), _fighter("ASH_SCOUT", 1)]
    state = _board(fighters)

    _heal_all(state)
    _heal_all(state)

    assert [f.might_bonus for f in fighters] == [1, 1]


def test_a_fighter_taken_away_by_a_reaction_is_not_healed():
    state = _board([_fighter("CALLER", 0), _fighter("ASH_SCOUT", 1)])
    _own_card(state, "CALLER", _block("ON_HEALED", "RETURN_TO_HAND", "SELF"))
    caller, scout = state.players[ME].paths[:2]

    _heal_all(state)

    assert state.players[ME].paths[0] is None
    assert (caller.endurance, scout.endurance) == (7, 7)
    assert state.players[ME].hand == ["CALLER"]


def test_damage_and_healing_count_separately():
    """A fighter that heals when it is hurt may react to that healing as well."""
    state = _board([_fighter("PHOENIX", 0)])
    _own_card(
        state,
        "PHOENIX",
        _block("ON_DAMAGED", "HEAL", "SELF", 1),
        _block("ON_HEALED", "MIGHT_MOD", "SELF", 1),
    )

    damage_fighter(state, ME, 0, 2)

    phoenix = state.players[ME].paths[0]
    assert (phoenix.endurance, phoenix.might_bonus) == (4, 1)


def test_nothing_reacts_after_the_duel_has_ended():
    veteran = _fighter("SCARRED_VETERAN")
    state = _board([veteran])
    state.phase = TurnPhase.FINISHED

    damage_fighter(state, ME, 0, 1)

    assert veteran.might_bonus == 0


def test_a_saved_duel_from_before_reactions_still_loads():
    data = _fighter("SCARRED_VETERAN").model_dump()
    del data["reaction_rounds"]

    assert FighterInstance(**data).reaction_rounds == {}


def test_rules_text_names_the_limit_and_only_fighters_react():
    veteran = BASE_SET_CARDS["SCARRED_VETERAN"]
    assert veteran.rules_text == "When damaged (once per round): give this fighter +1 Might."

    block = _block("ON_HEALED", "DRAW", "SELF_VITALITY")
    assert dead_ability_reason(CardKind.FIGHTER, block) is None
    assert "never happens" in dead_ability_reason(CardKind.SEAL, block)
