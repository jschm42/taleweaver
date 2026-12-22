"""Finds card abilities that are valid but never do anything in a duel."""

from __future__ import annotations

from typing import Optional

from backend.engine.cards.models import (
    HIGHEST_FACE,
    AbilityBlock,
    CardDefinition,
    CardKind,
    DicePrice,
    EffectType,
    TargetType,
    Trigger,
)
from backend.engine.cards.rules_text import render_ability_text

# Fighters answer to every trigger; tricks and seals are never on a path.
_TRIGGERS: dict[CardKind, set[Trigger]] = {
    CardKind.FIGHTER: set(Trigger),
    CardKind.TRICK: {Trigger.ON_PLAY},
    CardKind.SEAL: {
        Trigger.ON_PLAY,
        Trigger.ON_TURN_START,
        Trigger.ON_TURN_END,
        Trigger.ON_STAR_ROLLED,
    },
}
# Only these triggers know a die, so only they can meet a condition on its value.
_DIE_TRIGGERS = {Trigger.ON_DIE_ASSIGNED, Trigger.ON_ATTACK, Trigger.ON_STAR_ROLLED}
_NEEDS_SOURCE = {TargetType.SELF, TargetType.OPPOSITE_FIGHTER}
_ONE_FIGHTER = _NEEDS_SOURCE | {
    TargetType.ENEMY_FIGHTER,
    TargetType.ALLY_FIGHTER,
    TargetType.RANDOM_ENEMY_FIGHTER,
}
# Effects that are missing here ignore their target.
_TARGETS: dict[EffectType, set[TargetType]] = {
    EffectType.DAMAGE: _ONE_FIGHTER
    | {TargetType.ENEMY_VITALITY, TargetType.SELF_VITALITY, TargetType.ALL_ENEMY_FIGHTERS},
    EffectType.HEAL: _ONE_FIGHTER | {TargetType.SELF_VITALITY, TargetType.ALL_ALLY_FIGHTERS},
    EffectType.MIGHT_MOD: _ONE_FIGHTER | {TargetType.ALL_ALLY_FIGHTERS},
    EffectType.GRANT_KEYWORD: _ONE_FIGHTER,
    EffectType.RETURN_TO_HAND: _ONE_FIGHTER,
    EffectType.DESTROY: _ONE_FIGHTER,
}


def _asks_too_much(condition: AbilityBlock | DicePrice) -> bool:
    return max(condition.die_min or 0, condition.die_exact or 0) > HIGHEST_FACE


def dead_ability_reason(kind: CardKind, ability: AbilityBlock) -> Optional[str]:
    """Why the ability never has an effect on a card of this kind; None when it works."""
    if ability.trigger not in _TRIGGERS[kind]:
        return f"{ability.trigger.value} never happens on a {kind.value}"
    targets = _TARGETS.get(ability.effect)
    if targets is not None and ability.target not in targets:
        return f"{ability.effect.value} does nothing to {ability.target.value}"
    if targets is not None and kind is not CardKind.FIGHTER and ability.target in _NEEDS_SOURCE:
        return f"{ability.target.value} needs a fighter as its source"
    has_value_condition = ability.die_min is not None or ability.die_exact is not None
    if has_value_condition and ability.trigger not in _DIE_TRIGGERS:
        return f"{ability.trigger.value} has no die that could meet the condition"
    if _asks_too_much(ability):
        return f"the dice show {HIGHEST_FACE} at most"
    return None


def card_findings(card: CardDefinition) -> list[str]:
    """Everything on the card that looks meaningful but never works."""
    findings = []
    for ability in card.abilities:
        reason = dead_ability_reason(card.kind, ability)
        if reason:
            findings.append(f"'{render_ability_text(ability)}' has no effect: {reason}.")
    if card.dice_price is not None and _asks_too_much(card.dice_price):
        findings.append(f"Its dice price can never be paid: the dice show {HIGHEST_FACE} at most.")
    if card.keywords and card.kind is not CardKind.FIGHTER:
        findings.append("Keywords only work on fighters.")
    return findings
