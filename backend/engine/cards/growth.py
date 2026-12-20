"""Values that grow during a duel: Thorns, Wall and Might, raised by dice given up one by one."""

from __future__ import annotations

from backend.engine.cards.models import (
    BLOCK_REDUCTION,
    GROWING_KEYWORDS,
    AbilityBlock,
    EffectType,
    Keyword,
    TargetType,
    Trigger,
    keyword_value,
    parse_keyword,
)
from backend.engine.cards.state import FighterInstance, HitReduction


def is_growth(ability: AbilityBlock) -> bool:
    """One die for a permanent bonus of the fighter itself; may be used once per unused die."""
    if ability.trigger is not Trigger.ON_SACRIFICE or ability.dice_cost != 1:
        return False
    if ability.target is not TargetType.SELF or ability.per_discard is not None:
        return False
    if ability.effect is EffectType.MIGHT_MOD:
        return ability.amount > 0
    return (
        ability.effect is EffectType.GRANT_KEYWORD
        and ability.keyword is not None
        and parse_keyword(ability.keyword)[0] in GROWING_KEYWORDS
    )


def add_keyword(keywords: list[str], raw: str) -> bool:
    """Add a keyword in place; Thorns and Wall add up. False when nothing changed."""
    keyword, value = parse_keyword(raw)
    if keyword not in GROWING_KEYWORDS:
        if raw in keywords:
            return False
        keywords.append(raw)
        return True
    total = keyword_value(keywords, keyword) + value
    others = [known for known in keywords if parse_keyword(known)[0] is not keyword]
    keywords[:] = [*others, f"{keyword.value}:{total}"]
    return True


def reduce_hit(
    fighter: FighterInstance, raw_amount: int, round_number: int, *, is_attack: bool
) -> HitReduction:
    """What block, Tough and Wall leave of one hit; Wall always lets 1 damage through."""
    blocked = min(BLOCK_REDUCTION, raw_amount) if is_attack and fighter.blocking else 0
    left = raw_amount - blocked
    first_hit = fighter.tough_used_round != round_number
    tough = min(left, keyword_value(fighter.keywords, Keyword.TOUGH)) if first_hit else 0
    left -= tough
    wall = min(max(0, left - 1), keyword_value(fighter.keywords, Keyword.WALL))
    return HitReduction(amount=left - wall, blocked=blocked, tough=tough, wall=wall)
