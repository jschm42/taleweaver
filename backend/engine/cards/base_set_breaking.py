"""The cards of the Core set that break seals or destroy a fighter."""

from __future__ import annotations

from backend.engine.cards.base_card_builders import ability as _ab
from backend.engine.cards.base_card_builders import base_card as _card
from backend.engine.cards.models import (
    CardDefinition,
    CardKind,
    DicePrice,
    EffectType,
    Rarity,
    TargetType,
    Trigger,
)

BREAKING_CARDS: list[CardDefinition] = [
    _card(
        "WAX_THIEF",
        "Wax Thief",
        CardKind.FIGHTER,
        2,
        might=2,
        endurance=3,
        abilities=[_ab(Trigger.ON_PLAY, EffectType.BREAK_SEAL, TargetType.ENEMY_SEAL, 1)],
        flavor="Her pockets are full of other people's promises.",
    ),
    _card(
        "UNMAKE",
        "Unmake",
        CardKind.TRICK,
        1,
        abilities=[
            _ab(Trigger.ON_PLAY, EffectType.BREAK_SEAL, TargetType.ENEMY_SEAL, 1),
            _ab(Trigger.ON_PLAY, EffectType.DRAW, TargetType.SELF_VITALITY, 1),
        ],
        rarity=Rarity.UNCOMMON,
        flavor="Say the word backwards and mean it.",
    ),
    _card(
        "LAST_TOLL",
        "Last Toll",
        CardKind.TRICK,
        3,
        price=DicePrice(count=1, die_min=5),
        abilities=[_ab(Trigger.ON_PLAY, EffectType.DESTROY, TargetType.ENEMY_FIGHTER, 1)],
        rarity=Rarity.RARE,
        flavor="The bell rings once. It never needs to ring twice.",
    ),
]
