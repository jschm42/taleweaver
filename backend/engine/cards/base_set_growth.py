"""The cards of the Core set around Thorns, Wall and fighters that grow with sacrificed dice."""

from __future__ import annotations

from backend.engine.cards.base_card_builders import ability as _ab
from backend.engine.cards.base_card_builders import base_card as _card
from backend.engine.cards.models import (
    AbilityBlock,
    CardDefinition,
    CardKind,
    EffectType,
    Rarity,
    TargetType,
    Trigger,
)


def _grows(effect: EffectType, *, amount: int = 1, keyword: str | None = None) -> AbilityBlock:
    return _ab(Trigger.ON_SACRIFICE, effect, TargetType.SELF, amount, keyword=keyword, dice=1)


GROWTH_CARDS: list[CardDefinition] = [
    _card(
        "BRAMBLE_WARD",
        "Bramble Ward",
        CardKind.FIGHTER,
        2,
        might=1,
        endurance=4,
        keywords=["THORNS:1"],
        abilities=[_grows(EffectType.GRANT_KEYWORD, keyword="THORNS:1")],
        rarity=Rarity.UNCOMMON,
        flavor="It was a hedge once. Then somebody tried to cut it.",
    ),
    _card(
        "MORTAR_GOLEM",
        "Mortar Golem",
        CardKind.FIGHTER,
        3,
        might=1,
        endurance=4,
        keywords=["WALL:1"],
        abilities=[_grows(EffectType.GRANT_KEYWORD, keyword="WALL:1")],
        rarity=Rarity.UNCOMMON,
        flavor="Brick by brick, it forgets how to fall.",
    ),
    _card(
        "PIP_EATER",
        "Pip Eater",
        CardKind.FIGHTER,
        3,
        might=2,
        endurance=5,
        abilities=[_grows(EffectType.MIGHT_MOD)],
        rarity=Rarity.UNCOMMON,
        flavor="Do not leave your dice on the table overnight.",
    ),
    _card(
        "CROWN_OF_BRIARS",
        "Crown of Briars",
        CardKind.TRICK,
        1,
        abilities=[
            _ab(
                Trigger.ON_PLAY,
                EffectType.GRANT_KEYWORD,
                TargetType.ALLY_FIGHTER,
                1,
                keyword="THORNS:2",
            )
        ],
        flavor="Heavy is the head, and nobody dares to touch it.",
    ),
]
