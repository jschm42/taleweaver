"""The cards of the Core set that grow stronger with the discard piles."""

from __future__ import annotations

from backend.engine.cards.base_card_builders import ability as _ab
from backend.engine.cards.base_card_builders import base_card as _card
from backend.engine.cards.models import (
    CardDefinition,
    CardKind,
    DiscardPile,
    DiscardScaling,
    EffectType,
    Rarity,
    TargetType,
    Trigger,
)


def _per(cards: int, pile: DiscardPile = DiscardPile.OWN) -> DiscardScaling:
    return DiscardScaling(pile=pile, cards=cards)


DISCARD_CARDS: list[CardDefinition] = [
    _card(
        "GRAVE_TENDER",
        "Grave Tender",
        CardKind.FIGHTER,
        3,
        might=1,
        endurance=5,
        abilities=[
            _ab(Trigger.ON_PLAY, EffectType.MIGHT_MOD, TargetType.SELF, 1, per_discard=_per(2))
        ],
        rarity=Rarity.UNCOMMON,
        flavor="She knows every name, and they all still owe her a favour.",
    ),
    _card(
        "CARRION_CROW",
        "Carrion Crow",
        CardKind.FIGHTER,
        2,
        might=1,
        endurance=2,
        keywords=["SWIFT"],
        abilities=[
            _ab(
                Trigger.ON_PLAY,
                EffectType.DAMAGE,
                TargetType.ENEMY_VITALITY,
                1,
                per_discard=_per(3, DiscardPile.ENEMY),
            )
        ],
        flavor="It follows the winning side. It is never wrong.",
    ),
    _card(
        "OSSUARY_GIANT",
        "Ossuary Giant",
        CardKind.FIGHTER,
        5,
        might=1,
        endurance=7,
        keywords=["BREAKTHROUGH"],
        abilities=[
            _ab(Trigger.ON_PLAY, EffectType.MIGHT_MOD, TargetType.SELF, 1, per_discard=_per(1))
        ],
        rarity=Rarity.RARE,
        flavor="Built from everyone who said it could not stand.",
    ),
    _card(
        "LAST_RITES",
        "Last Rites",
        CardKind.TRICK,
        2,
        abilities=[
            _ab(
                Trigger.ON_PLAY, EffectType.DAMAGE, TargetType.ENEMY_FIGHTER, 1, per_discard=_per(1)
            )
        ],
        rarity=Rarity.UNCOMMON,
        flavor="One candle for each of them, and one for you.",
    ),
]
