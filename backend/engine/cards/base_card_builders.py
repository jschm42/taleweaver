"""Short constructors for the cards of the Talewyrd Core set."""

from __future__ import annotations

from backend.engine.cards.models import (
    AbilityBlock,
    CardDefinition,
    CardKind,
    DicePrice,
    DiscardScaling,
    EffectType,
    Rarity,
    TargetType,
    Trigger,
)
from backend.engine.cards.rules_text import render_rules_text


def ability(
    trigger: Trigger,
    effect: EffectType,
    target: TargetType,
    amount: int = 0,
    *,
    keyword: str | None = None,
    die_min: int | None = None,
    die_exact: int | None = None,
    pair: bool = False,
    dice: int | None = None,
    per_discard: DiscardScaling | None = None,
) -> AbilityBlock:
    return AbilityBlock(
        trigger=trigger,
        effect=effect,
        target=target,
        amount=amount,
        keyword=keyword,
        die_min=die_min,
        die_exact=die_exact,
        pair=pair,
        dice_cost=dice,
        per_discard=per_discard,
    )


DEFAULT_AUTHOR = "Jean Schmitz"
DEFAULT_COPYRIGHT = "© 2026 by Jean Schmitz"
DEFAULT_LICENSE = "CC BY 4.0"
DEFAULT_LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"


def base_card(
    card_id: str,
    name: str,
    kind: CardKind,
    cost: int,
    *,
    might: int = 0,
    endurance: int = 0,
    duration: int | None = None,
    keywords: list[str] | None = None,
    abilities: list[AbilityBlock] | None = None,
    rarity: Rarity = Rarity.COMMON,
    flavor: str = "",
    price: DicePrice | None = None,
    age_rating: int = 12,
    author: str = DEFAULT_AUTHOR,
    copyright: str = DEFAULT_COPYRIGHT,
    license: str = DEFAULT_LICENSE,
    license_url: str = DEFAULT_LICENSE_URL,
) -> CardDefinition:
    card = CardDefinition(
        id=card_id,
        set_id="CORE",
        name=name,
        kind=kind,
        cost=cost,
        dice_price=price,
        might=might,
        endurance=endurance,
        duration=duration,
        keywords=list(keywords or []),
        abilities=list(abilities or []),
        rarity=rarity,
        origin="base",
        flavor=flavor,
        age_rating=age_rating,
        author=author,
        copyright=copyright,
        license=license,
        license_url=license_url,
    )
    card.rules_text = render_rules_text(card)
    return card
