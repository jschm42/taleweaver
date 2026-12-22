"""The cards of the Core set that avoid a strike back or fly over fighters, and those that stop them."""

from __future__ import annotations

from backend.engine.cards.base_card_builders import ability as _ab
from backend.engine.cards.base_card_builders import base_card as _card
from backend.engine.cards.models import (
    CardDefinition,
    CardKind,
    EffectType,
    Rarity,
    TargetType,
    Trigger,
)

EVASION_CARDS: list[CardDefinition] = [
    _card(
        "HEDGE_SLINGER",
        "Hedge Slinger",
        CardKind.FIGHTER,
        1,
        might=1,
        endurance=2,
        keywords=["RANGED"],
        flavor="She has never met anyone she hit.",
    ),
    _card(
        "QUARRY_ARCHER",
        "Quarry Archer",
        CardKind.FIGHTER,
        3,
        might=3,
        endurance=2,
        keywords=["RANGED"],
        rarity=Rarity.UNCOMMON,
        flavor="The echo arrives before the arrow does.",
    ),
    _card(
        "PAPER_KESTREL",
        "Paper Kestrel",
        CardKind.FIGHTER,
        2,
        might=1,
        endurance=2,
        keywords=["SOARING"],
        flavor="Folded from a letter nobody dared to send.",
    ),
    _card(
        "BELL_HERON",
        "Bell Heron",
        CardKind.FIGHTER,
        4,
        might=3,
        endurance=3,
        keywords=["SOARING"],
        rarity=Rarity.RARE,
        flavor="You hear it toll above you, and then it is too late.",
    ),
    _card(
        "BELFRY_WATCHER",
        "Belfry Watcher",
        CardKind.FIGHTER,
        2,
        might=2,
        endurance=3,
        keywords=["SKYWATCH"],
        flavor="He counts the birds, and tonight there is one too many.",
    ),
    _card(
        "ROOFTOP_NETTER",
        "Rooftop Netter",
        CardKind.FIGHTER,
        3,
        might=1,
        endurance=4,
        keywords=["WARDEN", "SKYWATCH"],
        rarity=Rarity.UNCOMMON,
        flavor="Everything that flies has to come down somewhere.",
    ),
    _card(
        "BORROWED_WINGS",
        "Borrowed Wings",
        CardKind.TRICK,
        1,
        abilities=[
            _ab(
                Trigger.ON_PLAY,
                EffectType.GRANT_KEYWORD,
                TargetType.ALLY_FIGHTER,
                1,
                keyword="SOARING",
            ),
            _ab(Trigger.ON_PLAY, EffectType.MIGHT_MOD, TargetType.ALLY_FIGHTER, 1),
        ],
        rarity=Rarity.UNCOMMON,
        flavor="The owner wants them back by dawn.",
    ),
]
