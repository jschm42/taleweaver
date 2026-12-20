"""Deterministic rules text generation and point-budget balancing for Talewyrd cards."""

from __future__ import annotations

from pydantic import BaseModel

from backend.engine.cards.models import (
    AbilityBlock,
    CardDefinition,
    CardKind,
    DicePrice,
    EffectType,
    Keyword,
    Rarity,
    TargetType,
    Trigger,
    parse_keyword,
)

_KEYWORD_LABELS: dict[Keyword, str] = {
    Keyword.SWIFT: "Swift",
    Keyword.WARDEN: "Warden",
    Keyword.BREAKTHROUGH: "Breakthrough",
    Keyword.TOUGH: "Tough",
    Keyword.LUCKY: "Lucky",
    Keyword.ECHO: "Echo",
    Keyword.SPARK: "Spark",
    Keyword.TWIN: "Twin",
    Keyword.SLUGGISH: "Sluggish",
}

_VALUED_KEYWORDS = {Keyword.TOUGH, Keyword.SPARK}

_TRIGGER_LABELS: dict[Trigger, str] = {
    Trigger.ON_PLAY: "When played",
    Trigger.ON_DIE_ASSIGNED: "When a die is assigned",
    Trigger.ON_ATTACK: "When attacking",
    Trigger.ON_FALL: "When it falls",
    Trigger.ON_TURN_START: "At turn start",
    Trigger.ON_TURN_END: "At turn end",
    Trigger.ON_STAR_ROLLED: "When a star is rolled",
    Trigger.ON_SACRIFICE: "Sacrifice dice",
}

_TARGET_LABELS: dict[TargetType, str] = {
    TargetType.SELF: "this fighter",
    TargetType.SELF_VITALITY: "your Vitality",
    TargetType.ENEMY_VITALITY: "enemy Vitality",
    TargetType.OPPOSITE_FIGHTER: "the opposite fighter",
    TargetType.ENEMY_FIGHTER: "an enemy fighter",
    TargetType.ALLY_FIGHTER: "an allied fighter",
    TargetType.ALL_ENEMY_FIGHTERS: "all enemy fighters",
    TargetType.ALL_ALLY_FIGHTERS: "all allied fighters",
    TargetType.RANDOM_ENEMY_FIGHTER: "a random enemy fighter",
    TargetType.ASSIGNED_DIE: "the assigned die",
}

_KEYWORD_COSTS: dict[Keyword, float] = {
    Keyword.SWIFT: 1.5,
    Keyword.WARDEN: 1.5,
    Keyword.BREAKTHROUGH: 1.0,
    Keyword.TOUGH: 1.5,
    Keyword.LUCKY: 1.5,
    Keyword.ECHO: 2.0,
    Keyword.SPARK: 1.2,
    Keyword.TWIN: 1.5,
    # A drawback: it makes room for other values.
    Keyword.SLUGGISH: -1.5,
}

_EFFECT_UNIT_COST: dict[EffectType, float] = {
    EffectType.DAMAGE: 1.1,
    EffectType.HEAL: 0.9,
    EffectType.DRAW: 2.2,
    EffectType.EMBER: 1.5,
    EffectType.REROLL: 1.0,
    EffectType.DIE_MOD: 1.2,
    EffectType.MIGHT_MOD: 1.5,
    EffectType.GRANT_KEYWORD: 1.8,
    EffectType.RETURN_TO_HAND: 2.0,
}

_TARGET_MULT: dict[TargetType, float] = {
    TargetType.ALL_ENEMY_FIGHTERS: 1.8,
    TargetType.ALL_ALLY_FIGHTERS: 1.7,
    TargetType.RANDOM_ENEMY_FIGHTER: 0.85,
    TargetType.OPPOSITE_FIGHTER: 0.9,
}

_TRIGGER_MULT: dict[Trigger, float] = {
    Trigger.ON_PLAY: 1.0,
    Trigger.ON_DIE_ASSIGNED: 0.9,
    Trigger.ON_ATTACK: 1.2,
    Trigger.ON_FALL: 0.8,
    Trigger.ON_TURN_START: 1.3,
    Trigger.ON_TURN_END: 1.2,
    Trigger.ON_STAR_ROLLED: 0.75,
}

# Budget points per die of a dice price, and the most that a rare face adds to it.
_DIE_POINTS = 2.0
_RARE_FACE_POINTS = 2.5

# The dice are most of the price, so the effect weighs less on the card's budget.
_SACRIFICE_MULT = {1: 0.75, 2: 0.5, 3: 0.35}


def format_keyword(raw: str) -> str:
    """Format a single keyword tag for player-facing display."""
    kw, val = parse_keyword(raw)
    label = _KEYWORD_LABELS[kw]
    return f"{label} {val}" if kw in _VALUED_KEYWORDS else label


def _format_condition(ability: AbilityBlock) -> str:
    parts: list[str] = []
    if ability.die_exact is not None:
        parts.append(f"on a die of exactly {ability.die_exact}")
    elif ability.die_min is not None:
        parts.append(f"with a die of {ability.die_min} or more")
    if ability.pair:
        parts.append("if you have a pair")
    return " and ".join(parts)


def _format_effect(ability: AbilityBlock) -> str:
    target = _TARGET_LABELS[ability.target]
    amt = ability.amount
    sign = "+" if amt >= 0 else ""
    draw_noun = "card" if amt == 1 else "cards"
    kw = format_keyword(ability.keyword) if ability.keyword else ""
    templates: dict[EffectType, str] = {
        EffectType.DAMAGE: f"deal {amt} damage to {target}",
        EffectType.HEAL: f"restore {amt} to {target}",
        EffectType.DRAW: f"draw {amt} {draw_noun}",
        EffectType.EMBER: f"gain {amt} Ember",
        EffectType.REROLL: "gain an extra reroll",
        EffectType.DIE_MOD: f"give {target} {sign}{amt}",
        EffectType.MIGHT_MOD: f"give {target} {sign}{amt} Might",
        EffectType.GRANT_KEYWORD: f"grant {kw} to {target}" if kw else "apply effect",
        EffectType.RETURN_TO_HAND: f"return {target} to its owner's hand",
    }
    return templates.get(ability.effect, "apply effect")


def render_ability_text(ability: AbilityBlock) -> str:
    """Render one ability block into readable English rules text."""
    cond = _format_condition(ability)
    effect = _format_effect(ability)
    if ability.trigger is Trigger.ON_DIE_ASSIGNED and cond:
        return f"{cond.capitalize()}: {effect}."
    if ability.trigger is Trigger.ON_SACRIFICE:
        noun = "die" if ability.dice_cost == 1 else "dice"
        return f"Sacrifice {ability.dice_cost} {noun}: {effect}."
    trigger = _TRIGGER_LABELS[ability.trigger]
    if cond:
        return f"{trigger} {cond}: {effect}."
    return f"{trigger}: {effect}."


def render_dice_price(price: DicePrice) -> str:
    """The dice a card costs in words, e.g. ``2 dice showing 6``."""
    text = f"{price.count} {'die' if price.count == 1 else 'dice'}"
    if price.die_exact is not None:
        return f"{text} showing {price.die_exact}"
    return f"{text} of {price.die_min} or more" if price.die_min is not None else text


def render_rules_text(card: CardDefinition) -> str:
    """Build a card's rules text deterministically from its keywords and abilities."""
    sentences: list[str] = []
    if card.dice_price is not None:
        sentences.append(f"Costs {render_dice_price(card.dice_price)}.")
    if card.kind is CardKind.SEAL:
        if card.duration is None:
            sentences.append("Permanent seal.")
        else:
            noun = "turn" if card.duration == 1 else "turns"
            sentences.append(f"Lasts {card.duration} {noun}.")
    if card.keywords:
        kw_text = ", ".join(format_keyword(kw) for kw in card.keywords)
        sentences.append(f"{kw_text}.")
    for ability in card.abilities:
        sentences.append(render_ability_text(ability))
    return " ".join(sentences)


class CardBudgetReport(BaseModel):
    """Point-budget balance evaluation for one card."""

    used: float
    budget: float
    over_budget: bool
    margin: float


def _ability_cost(ability: AbilityBlock) -> float:
    unit = _EFFECT_UNIT_COST.get(ability.effect, 1.0)
    magnitude = max(1, abs(ability.amount))
    base = (
        unit
        if ability.effect in (EffectType.REROLL, EffectType.GRANT_KEYWORD)
        else unit * magnitude
    )
    trigger_mult = (
        _SACRIFICE_MULT[ability.dice_cost]
        if ability.dice_cost is not None
        else _TRIGGER_MULT.get(ability.trigger, 1.0)
    )
    cost = base * _TARGET_MULT.get(ability.target, 1.0) * trigger_mult
    if ability.die_min is not None and ability.die_min >= 4:
        cost *= 0.85 - (ability.die_min - 4) * 0.08
    if ability.die_exact is not None:
        cost *= 0.55
    if ability.pair:
        cost *= 0.7
    return cost


def _dice_price_points(price: DicePrice) -> float:
    """What the dice add to the budget: the rarer the faces on a d6, the more."""
    chance = 1.0
    if price.die_exact is not None:
        chance = 1 / 6
    elif price.die_min is not None:
        chance = max(1, 7 - price.die_min) / 6
    return price.count * (_DIE_POINTS + _RARE_FACE_POINTS * (1 - chance))


def evaluate_card_budget(card: CardDefinition) -> CardBudgetReport:
    """Evaluate a card's stat and ability power against the budget its Ember and dice allow."""
    budget = 3.0 + card.cost * 3.0 + (1.0 if card.rarity is Rarity.LEGENDARY else 0.0)
    if card.dice_price is not None:
        budget += _dice_price_points(card.dice_price)
    used = 0.0
    if card.kind is CardKind.FIGHTER:
        used += card.might * 1.4 + card.endurance * 1.0
    for raw in card.keywords:
        kw, val = parse_keyword(raw)
        used += _KEYWORD_COSTS[kw] * (val if kw in _VALUED_KEYWORDS else 1.0)
    seal_mult = 1.0
    if card.kind is CardKind.SEAL:
        seal_mult = 1.3 if card.duration is None else min(1.25, 0.7 + card.duration * 0.15)
    ability_points = sum(_ability_cost(ab) for ab in card.abilities)
    used += ability_points * (seal_mult if card.kind is CardKind.SEAL else 1.0)
    used_r = round(used, 2)
    budget_r = round(budget, 2)
    margin = round(budget_r - used_r, 2)
    return CardBudgetReport(
        used=used_r,
        budget=budget_r,
        over_budget=used_r > budget_r,
        margin=margin,
    )
