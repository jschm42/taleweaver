"""Unit tests for the Talewyrd K1 rules core."""

from __future__ import annotations

import pytest

from backend.engine.cards.ai import choose_action
from backend.engine.cards.banter import (
    character_persona_summary,
    clean_banter_line,
    generate_opponent_line,
)
from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.dice_conditions import has_pair
from backend.engine.cards.dice_sets import DICE_PRESETS
from backend.engine.cards.effects import damage_fighter, draw_cards
from backend.engine.cards.models import (
    AbilityBlock,
    AiSkill,
    CardDefinition,
    CardKind,
    DeckDefinition,
    DeckEntry,
    DieDefinition,
    DuelSide,
    EffectType,
    Rarity,
    RulesVariant,
    TargetType,
    Trigger,
    TurnPhase,
)
from backend.engine.cards.power import PowerRating
from backend.engine.cards.rules_text import (
    evaluate_card_budget,
    render_ability_text,
    render_rules_text,
)
from backend.engine.cards.runner import DuelRunner, RuleViolationError
from backend.engine.cards.state import DuelAction, FighterInstance, RolledDie, public_match_view
from backend.engine.cards.validation import validate_deck


def _quick_match(seed: int = 123):
    runner = DuelRunner()
    state = runner.start_match(
        STARTER_DECKS["STARTER_EMBER_QUICK"],
        STARTER_DECKS["STARTER_BASTION_QUICK"],
        BASE_SET_CARDS,
        variant=RulesVariant.QUICK,
        seed=seed,
    )
    return runner, state


def test_base_set_has_200_cards_and_all_starters_are_valid():
    # Arrange & Act
    assert len(BASE_SET_CARDS) == 200
    for card in BASE_SET_CARDS.values():
        assert card.rules_text == render_rules_text(card)
        budget = evaluate_card_budget(card)
        assert budget.rating is not PowerRating.OVERPOWERED, f"{card.id}: {budget}"

    for deck in STARTER_DECKS.values():
        result = validate_deck(deck, BASE_SET_CARDS)
        # Assert
        assert result.valid, f"{deck.id} invalid: {result.errors}"
        assert result.warnings == [], f"{deck.id} warnings: {result.warnings}"
        assert all(entry.count == 1 for entry in deck.cards), f"{deck.id} has duplicate cards"


def test_deck_validation_rejects_bad_counts_and_legendaries():
    # Arrange
    legendary = next(c for c in BASE_SET_CARDS.values() if c.rarity is Rarity.LEGENDARY)
    common = next(c for c in BASE_SET_CARDS.values() if c.rarity is Rarity.COMMON)
    deck = DeckDefinition(
        id="BAD",
        name="Bad Deck",
        variant=RulesVariant.QUICK,
        cards=[
            DeckEntry(card_id=legendary.id, count=2),
            DeckEntry(card_id=common.id, count=3),
            DeckEntry(card_id="DOES_NOT_EXIST", count=1),
        ],
    )

    # Act
    result = validate_deck(deck, BASE_SET_CARDS)

    # Assert
    assert not result.valid
    assert any("Unknown card" in e for e in result.errors)
    assert any("limit of 2 copies" in e for e in result.errors)
    assert any("legendary" in e.lower() for e in result.errors)
    assert any("15 cards" in e for e in result.errors)


def test_deterministic_seed_replay_and_hidden_hand():
    # Arrange & Act
    _, s1 = _quick_match(seed=777)
    _, s2 = _quick_match(seed=777)
    view = public_match_view(s1, DuelSide.PLAYER)

    # Assert
    assert s1.players[DuelSide.PLAYER].hand == s2.players[DuelSide.PLAYER].hand
    assert s1.players[DuelSide.PLAYER].rolled_dice == s2.players[DuelSide.PLAYER].rolled_dice
    assert len(view["you"]["hand"]) == 4
    assert view["opponent"]["hand"] == []
    assert view["opponent"]["hand_count"] == 5


def test_keywords_swift_warden_breakthrough_tough_lucky_echo_spark():
    # Arrange
    runner, state = _quick_match(seed=10)
    p = state.players[DuelSide.PLAYER]
    o = state.players[DuelSide.OPPONENT]
    p.paths = [None, None, None]
    o.paths = [None, None, None]
    p.ember = 7
    p.rolled_dice = [
        RolledDie(die_id="d1", name="d6", sides=6, raw_value=6, resolved_value=6),
        RolledDie(die_id="d2", name="d6", sides=6, raw_value=5, resolved_value=5),
    ]
    # Add SWIFT + SPARK fighter and play it on path 0
    swift_card = CardDefinition(
        id="TEST_SWIFT",
        name="Test Swift",
        kind=CardKind.FIGHTER,
        cost=1,
        might=3,
        endurance=3,
        keywords=["SWIFT", "SPARK:2", "BREAKTHROUGH", "LUCKY"],
    )
    state.card_catalog[swift_card.id] = swift_card
    p.hand = [swift_card.id]
    o.paths[1] = FighterInstance(
        uid="ow1",
        card_id="BASTION_WATCH",
        name="Warden Dummy",
        path=1,
        might=1,
        endurance=3,
        max_endurance=3,
        keywords=["WARDEN", "TOUGH:1"],
        played_on_round=0,
    )
    o_vit_before = o.vitality

    # Act: play Spark fighter -> Spark deals 2 to empty path 0 -> opponent vitality -2
    state = runner.apply_action(state, DuelAction(kind="play_card", hand_index=0, path=0))
    assert state.players[DuelSide.OPPONENT].vitality == o_vit_before - 2

    # Assign 6 die (a high roll plus Lucky: 3+2+1 = 6 damage) to Swift fighter on path 0
    state = runner.apply_action(state, DuelAction(kind="assign_die_attack", die_index=0, path=0))
    state = runner.apply_action(state, DuelAction(kind="end_turn"))

    # Assert: Warden on path 1 intercepted, Tough reduced 6->5, killed 3HP Warden, Breakthrough dealt 2
    assert state.players[DuelSide.OPPONENT].paths[1] is None
    assert state.players[DuelSide.OPPONENT].vitality == o_vit_before - 2 - 2

    # Echo returns once on fall
    echo_fighter = FighterInstance(
        uid="ef1",
        card_id="MOTH_ECHO",
        name="Moth Echo",
        path=0,
        might=1,
        endurance=1,
        max_endurance=1,
        keywords=["ECHO"],
        played_on_round=0,
    )
    state.players[DuelSide.PLAYER].paths[0] = echo_fighter
    state.players[DuelSide.PLAYER].hand = []
    damage_fighter(state, DuelSide.PLAYER, 0, 5)
    assert state.players[DuelSide.PLAYER].paths[0] is None
    assert "MOTH_ECHO" in state.players[DuelSide.PLAYER].hand


def test_star_joker_die_reroll_trade_ember_and_twin():
    # Arrange
    runner, state = _quick_match(seed=42)
    p = state.players[DuelSide.PLAYER]
    p.ember = 3
    state.card_catalog["PAIR_JUGGLER"] = BASE_SET_CARDS["PAIR_JUGGLER"].model_copy(deep=True)
    p.paths = [
        FighterInstance(
            uid="tf1",
            card_id="PAIR_JUGGLER",
            name="Pair Juggler",
            path=0,
            might=2,
            endurance=4,
            max_endurance=4,
            keywords=["TWIN"],
            played_on_round=0,
        ),
        None,
        None,
    ]
    p.rolled_dice = [
        RolledDie(die_id="s1", name="Star d6", sides=6, raw_value="STAR", is_star=True),
        RolledDie(die_id="d2", name="d6", sides=6, raw_value=4, resolved_value=4),
        RolledDie(die_id="d3", name="d6", sides=6, raw_value=4, resolved_value=4),
    ]
    assert has_pair(p.rolled_dice)

    # Reject missing star_value
    with pytest.raises(RuleViolationError):
        runner.apply_action(state, DuelAction(kind="assign_die_attack", die_index=0, path=0))

    # Act: choose 6 for Star die, trade die 1 for Ember, reroll die 2
    o_vit = state.players[DuelSide.OPPONENT].vitality
    state = runner.apply_action(
        state, DuelAction(kind="assign_die_attack", die_index=0, path=0, star_value=6)
    )
    state = runner.apply_action(state, DuelAction(kind="trade_die_ember", die_index=1))
    assert state.players[DuelSide.PLAYER].ember == 4

    # Only one die per turn becomes Ember
    kinds = {action.kind for action in runner.legal_actions(state)}
    assert "reroll_die" in kinds and "trade_die_ember" not in kinds
    with pytest.raises(RuleViolationError, match="already traded"):
        runner.apply_action(state, DuelAction(kind="trade_die_ember", die_index=2))
    state = runner.apply_action(state, DuelAction(kind="reroll_die", die_index=2))
    assert state.players[DuelSide.PLAYER].reroll_used is True

    # Cannot reroll twice in one turn without extra_rerolls
    with pytest.raises(RuleViolationError):
        runner.apply_action(state, DuelAction(kind="reroll_die", die_index=2))

    # End turn -> Twin doubles Pair Juggler's 1 ON_ATTACK damage to 2, plus 2+2 attack = 6
    state.players[DuelSide.OPPONENT].paths = [None, None, None]
    state.players[DuelSide.PLAYER].rolled_dice[2].resolved_value = 4
    state = runner.apply_action(state, DuelAction(kind="end_turn"))
    assert state.players[DuelSide.OPPONENT].vitality == o_vit - 6


def test_star_rolled_trigger_and_empty_deck_fatigue_and_seal_expiry():
    # Arrange
    runner, state = _quick_match(seed=99)
    p = state.players[DuelSide.PLAYER]
    seal = CardDefinition(
        id="TEST_SEAL",
        name="Test Seal",
        kind=CardKind.SEAL,
        cost=1,
        duration=1,
        abilities=[
            AbilityBlock(
                trigger=Trigger.ON_STAR_ROLLED,
                effect=EffectType.HEAL,
                target=TargetType.SELF_VITALITY,
                amount=2,
            )
        ],
    )
    state.card_catalog[seal.id] = seal
    p.hand = [seal.id]
    p.ember = 3
    state = runner.apply_action(state, DuelAction(kind="play_card", hand_index=0))
    assert len(state.players[DuelSide.PLAYER].seals) == 1

    # End turn -> 1-turn seal expires
    state = runner.apply_action(state, DuelAction(kind="end_turn"))
    assert len(state.players[DuelSide.PLAYER].seals) == 0

    # Fatigue when deck is empty
    state.players[DuelSide.PLAYER].deck = []
    vit_before = state.players[DuelSide.PLAYER].vitality
    draw_cards(state, DuelSide.PLAYER, 2)
    assert state.players[DuelSide.PLAYER].vitality == vit_before - 4


def test_die_preset_validation_and_concede():
    # Arrange
    runner, state = _quick_match(seed=5)
    assert any(d.id == "STAR_D6" for d in DICE_PRESETS)

    with pytest.raises(ValueError):
        DieDefinition(id="BAD", name="Bad", sides=6, faces=[1, 2, 3])

    # Act
    finished = runner.apply_action(state, DuelAction(kind="concede"))

    # Assert
    assert finished.phase is TurnPhase.FINISHED
    assert finished.winner is DuelSide.OPPONENT


def test_structured_event_meta_for_animations():
    # Arrange
    runner, state = _quick_match(seed=33)
    kinds = {entry.kind: entry for entry in state.log}
    assert "turn_start" in kinds
    assert kinds["turn_start"].meta["side"] == "player"
    assert "roll" in kinds
    assert len(kinds["roll"].meta["dice"]) == 3

    p = state.players[DuelSide.PLAYER]
    o = state.players[DuelSide.OPPONENT]
    p.ember = 5
    p.paths = [None, None, None]
    o.paths = [
        FighterInstance(
            uid="of1",
            card_id="PEBBLE_GUARD",
            name="Pebble Guard",
            path=0,
            might=0,
            endurance=2,
            max_endurance=2,
            keywords=["TOUGH:1"],
            played_on_round=0,
        ),
        None,
        None,
    ]
    swift = CardDefinition(
        id="META_STRIKER",
        name="Meta Striker",
        kind=CardKind.FIGHTER,
        cost=1,
        might=3,
        endurance=3,
        keywords=["SWIFT", "SPARK:2"],
    )
    state.card_catalog[swift.id] = swift
    p.hand = [swift.id]
    p.rolled_dice = [
        RolledDie(die_id="d1", name="d6", sides=6, raw_value=4, resolved_value=4),
    ]

    # Act: play -> spark hits Tough fighter -> assign die -> attack kills it
    state = runner.apply_action(state, DuelAction(kind="play_card", hand_index=0, path=0))
    state = runner.apply_action(state, DuelAction(kind="assign_die_attack", die_index=0, path=0))
    state = runner.apply_action(state, DuelAction(kind="end_turn"))

    # Assert
    by_kind = [
        e for e in state.log if e.kind in ("play", "spark", "assign", "attack", "damage", "fall")
    ]
    play_ev = next(
        e for e in by_kind if e.kind == "play" and e.meta.get("card_id") == "META_STRIKER"
    )
    assert play_ev.meta["card_kind"] == "FIGHTER"
    assert play_ev.meta["path"] == 0

    spark_ev = next(e for e in by_kind if e.kind == "spark")
    assert spark_ev.meta["target_path"] == 0
    assert spark_ev.meta["amount"] == 2

    tough_dmg = next(e for e in by_kind if e.kind == "damage" and e.meta.get("tough_blocked") == 1)
    assert tough_dmg.meta["amount"] == 1

    assign_ev = next(e for e in by_kind if e.kind == "assign")
    assert assign_ev.meta["value"] == 4

    attack_ev = next(e for e in by_kind if e.kind == "attack")
    assert attack_ev.meta["attacker_path"] == 0
    assert attack_ev.meta["target_path"] == 0
    assert attack_ev.meta["amount"] == 4

    fall_ev = next(e for e in by_kind if e.kind == "fall")
    assert fall_ev.meta["fighter_uid"] == "of1"


@pytest.mark.asyncio
async def test_opponent_banter_uses_full_bio_and_emotion_tags():
    # Arrange
    sheet = {
        "name": "Captain Vael",
        "role": "Airship smuggler",
        "teaser": "Grins through storms.",
        "character": "Dry, theatrical, calls everyone land-bound.",
        "description": "Retired sky-captain who cheats only politely.",
        "goal": "Win back a brass sextant.",
        "tags": ["witty", "bold"],
    }
    persona = character_persona_summary(sheet)
    assert "Captain Vael" in persona
    assert "Dry, theatrical" in persona
    assert "brass sextant" in persona
    assert "witty, bold" in persona
    assert "Airship smuggler" in persona

    assert (
        clean_banter_line('<amused> "Bold move, land-bound!"') == "[amused] Bold move, land-bound!"
    )

    class _FakeLLM:
        def __init__(self):
            self.system_prompt = ""
            self.user_prompt = ""

        async def aexecute_simple_task(self, sys_prompt, user_prompt, model, **kwargs):
            self.system_prompt = sys_prompt
            self.user_prompt = user_prompt
            return '[mischievously] "Nice try, Rowan!"'

    class _FakeUser:
        llm_settings = {"small_model_provider": "ollama", "small_model": "llama3"}
        encrypted_api_keys = {}
        tts_settings = {"provider": "elevenlabs"}

    fake_llm = _FakeLLM()
    from unittest.mock import patch

    with patch("backend.engine.cards.banter.small_banter_llm", return_value=(fake_llm, "llama3")):
        line = await generate_opponent_line(
            _FakeUser(),
            sheet,
            "even",
            ["Round 1 starts"],
            player_name="Rowan",
            player_remark="Watch this play!",
            seed=7,
        )
    assert line == "[mischievously] Nice try, Rowan!"
    assert "VOICE DIRECTION" in fake_llm.system_prompt
    assert "exactly as this character would in an adventure" in fake_llm.system_prompt
    assert "Dry, theatrical" in fake_llm.user_prompt
    assert "Rowan" in fake_llm.user_prompt

    # Fallback lines also carry a leading canonical bracket tag
    class _NoLlmUser:
        llm_settings = {}
        encrypted_api_keys = {}
        tts_settings = {}

    fallback = await generate_opponent_line(_NoLlmUser(), sheet, "opening", [], seed=1)
    assert fallback.startswith("[") and "]" in fallback


def test_every_spent_die_is_named_in_the_log():
    """The client shows the opponent's dice from these events."""
    # Arrange
    runner, state = _quick_match(seed=3)

    # Act
    state = runner.apply_action(state, DuelAction(kind="trade_die_ember", die_index=1))

    # Assert
    event = next(e for e in state.log if e.kind == "ember")
    assert (event.meta["source"], event.meta["die_index"]) == ("die_trade", 1)


def _board_with(card_id: str, **overrides):
    """A quick match where the player's card stands on path 0, played a round ago."""
    runner, state = _quick_match(seed=5)
    card = BASE_SET_CARDS[card_id].model_copy(deep=True)
    state.card_catalog[card_id] = card
    state.round_number = 2
    player = state.players[DuelSide.PLAYER]
    fields = {"played_on_round": 1, "keywords": list(card.keywords), **overrides}
    player.paths = [
        FighterInstance(
            uid="own",
            card_id=card_id,
            name=card.name,
            path=0,
            might=card.might,
            endurance=card.endurance,
            max_endurance=card.endurance,
            **fields,
        ),
        None,
        None,
    ]
    state.players[DuelSide.OPPONENT].paths = [None, None, None]
    player.rolled_dice = [
        RolledDie(die_id=f"d{v}", name="d6", sides=6, raw_value=v, resolved_value=v)
        for v in (5, 1, 3)
    ]
    return runner, state, player


def _sacrifice(*dice: int) -> DuelAction:
    return DuelAction(kind="sacrifice_dice", fighter_uid="own", ability_index=0, dice=list(dice))


@pytest.mark.parametrize(
    ("card_id", "action"),
    [
        ("CHIMNEY_ROGUE", DuelAction(kind="assign_die_attack", die_index=0, path=0)),
        (
            "DICE_PEDDLER",
            DuelAction(kind="assign_die_ability", die_index=0, fighter_uid="own", ability_index=0),
        ),
    ],
)
def test_a_die_attacks_or_fires_an_ability_without_ember(card_id, action):
    # Arrange
    runner, state, player = _board_with(card_id)
    player.ember = 0

    # Act
    offered = {a.kind for a in runner.legal_actions(state)}
    after = runner.apply_action(state, action)

    # Assert
    assert action.kind in offered
    assert after.players[DuelSide.PLAYER].rolled_dice[0].assigned_to is not None
    assert after.players[DuelSide.PLAYER].ember == 0


def test_sacrificed_dice_fire_the_ability_without_ember():
    # Arrange
    runner, state, player = _board_with("ASHFALL_TITAN")
    player.ember = 0
    vitality = state.players[DuelSide.OPPONENT].vitality

    # Act
    after = runner.apply_action(state, _sacrifice(0, 1, 2))

    # Assert
    assert after.players[DuelSide.OPPONENT].vitality == vitality - 5
    assert all(die.assigned_to for die in after.players[DuelSide.PLAYER].rolled_dice)
    event = next(e for e in after.log if e.kind == "sacrifice")
    assert event.meta["die_indices"] == [0, 1, 2]


def test_a_sacrifice_needs_the_right_dice_but_no_waiting():
    # Arrange
    runner, state, _ = _board_with("PYRE_HERALD")

    # Act & Assert: wrong number, the same die twice, a spent die
    for dice in [(0,), (0, 0), (0, 1, 2)]:
        with pytest.raises(RuleViolationError, match="needs 2 different dice"):
            runner.apply_action(state, _sacrifice(*dice))
    spent = runner.apply_action(state, DuelAction(kind="trade_die_ember", die_index=0))
    with pytest.raises(RuleViolationError, match="already been used"):
        runner.apply_action(spent, _sacrifice(0, 1))

    # Also in the round it was played, although it cannot attack yet
    runner, state, _ = _board_with("PYRE_HERALD", played_on_round=2)
    offered = {action.kind for action in runner.legal_actions(state)}
    assert "sacrifice_dice" in offered and "assign_die_attack" not in offered
    assert runner.apply_action(state, _sacrifice(0, 1))


def test_a_fighter_takes_one_sacrifice_per_round():
    # Arrange
    runner, state, _ = _board_with("KINDLING_ACOLYTE")

    # Act: the offered action gives up the weakest die
    offered = [a for a in runner.legal_actions(state) if a.kind == "sacrifice_dice"]
    assert [a.dice for a in offered] == [[1]]
    after = runner.apply_action(state, offered[0])

    # Assert
    assert "sacrifice_dice" not in {a.kind for a in runner.legal_actions(after)}
    with pytest.raises(RuleViolationError, match="already taken a sacrifice"):
        runner.apply_action(after, _sacrifice(0))


def test_ai_plans_its_best_die_for_the_open_path():
    # Arrange
    runner, state, player = _board_with("CHIMNEY_ROGUE")
    player.ember = 1
    player.hand = []

    # Act
    action = choose_action(state, skill=AiSkill.ADEPT, runner=runner)

    # Assert
    assert (action.kind, action.die_index) == ("assign_die_attack", 0)


def test_dice_cost_belongs_to_sacrifice_abilities_only():
    played = AbilityBlock(
        trigger=Trigger.ON_PLAY, effect=EffectType.DRAW, target=TargetType.SELF, dice_cost=2
    )
    given_up = AbilityBlock(
        trigger=Trigger.ON_SACRIFICE,
        effect=EffectType.DRAW,
        target=TargetType.SELF,
        amount=1,
        die_min=5,
        dice_cost=2,
    )
    assert played.dice_cost is None
    assert given_up.die_min is None
    assert render_ability_text(given_up) == "Sacrifice 2 dice: draw 1 card."


def test_only_dice_that_meet_the_condition_may_fire_an_ability():
    # Arrange: one ability per condition, and a star that may count as any value
    runner, state, *_ = _board_with("BONE_GAMBLER")
    fire = {"trigger": "ON_DIE_ASSIGNED", "effect": "EMBER", "target": "SELF", "amount": 1}
    state.card_catalog["BONE_GAMBLER"].abilities = [
        AbilityBlock(**fire, die_min=5),
        AbilityBlock(**fire, die_exact=3),
        AbilityBlock(**fire, pair=True),
    ]
    player = state.players[DuelSide.PLAYER]
    player.ember = 5
    player.rolled_dice.append(
        RolledDie(die_id="star", name="Star d6", sides=6, raw_value="STAR", is_star=True)
    )

    # Act
    offers = [a for a in runner.legal_actions(state) if a.kind == "assign_die_ability"]

    # Assert: dice are 5, 1, 3 and the star, which takes the value each condition needs
    fits = sorted((a.die_index, a.ability_index, a.star_value) for a in offers)
    assert fits == [(0, 0, None), (2, 1, None), (3, 0, 6), (3, 1, 3), (3, 2, 5)]
    for action in offers:
        runner.apply_action(state, action)


def test_non_star_die_bonus_is_not_double_counted_for_abilities():
    # Arrange: raw 2 with bonus 1 has effective value 3, which must NOT satisfy die_min=4
    runner, state, *_ = _board_with("BONE_GAMBLER")
    state.card_catalog["BONE_GAMBLER"].abilities = [
        AbilityBlock(
            trigger="ON_DIE_ASSIGNED",
            effect="EMBER",
            target="SELF",
            amount=1,
            die_min=4,
        )
    ]
    player = state.players[DuelSide.PLAYER]
    player.rolled_dice = [
        RolledDie(die_id="d1", name="D6", sides=6, raw_value=2, resolved_value=2, bonus=1)
    ]

    # Act
    offers = [a for a in runner.legal_actions(state) if a.kind == "assign_die_ability"]

    # Assert
    assert offers == []
