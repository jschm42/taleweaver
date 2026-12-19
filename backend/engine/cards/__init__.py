"""Talewyrd card and dice game rules core (pure domain package)."""

from backend.engine.cards.ai import choose_action, run_opponent_turn, score_state
from backend.engine.cards.base_set import (
    BASE_SET_CARDS,
    DICE_PRESETS,
    STARTER_DECKS,
    random_fitting_starter,
)
from backend.engine.cards.models import (
    AiSkill,
    AiStyle,
    CardDefinition,
    CardKind,
    DeckDefinition,
    DeckEntry,
    DieDefinition,
    DuelSide,
    EffectType,
    Keyword,
    Rarity,
    RulesVariant,
    TargetType,
    Trigger,
    TurnPhase,
    default_dice_bag,
    standard_die,
)
from backend.engine.cards.rules_text import evaluate_card_budget, render_rules_text
from backend.engine.cards.runner import DuelRunner, RuleViolationError
from backend.engine.cards.state import DuelAction, MatchState, public_match_view
from backend.engine.cards.validation import DeckValidationResult, validate_deck

__all__ = [
    "AiSkill",
    "AiStyle",
    "BASE_SET_CARDS",
    "CardDefinition",
    "CardKind",
    "DICE_PRESETS",
    "DeckDefinition",
    "DeckEntry",
    "DeckValidationResult",
    "DieDefinition",
    "DuelAction",
    "DuelRunner",
    "DuelSide",
    "EffectType",
    "Keyword",
    "MatchState",
    "Rarity",
    "RuleViolationError",
    "RulesVariant",
    "STARTER_DECKS",
    "TargetType",
    "Trigger",
    "TurnPhase",
    "choose_action",
    "default_dice_bag",
    "evaluate_card_budget",
    "public_match_view",
    "random_fitting_starter",
    "render_rules_text",
    "run_opponent_turn",
    "score_state",
    "standard_die",
    "validate_deck",
]
