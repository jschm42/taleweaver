"""The cards of the Core set that react to damage and healing, and a trick that heals them."""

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

REACTION_CARDS: list[CardDefinition] = [
    _card(
        "HEARTH_TORTOISE",
        "Hearth Tortoise",
        CardKind.FIGHTER,
        2,
        might=0,
        endurance=6,
        abilities=[_ab(Trigger.ON_DAMAGED, EffectType.HEAL, TargetType.SELF_VITALITY, 2)],
        flavor="Knock on the shell and somebody puts the kettle on.",
    ),
    _card(
        "SCARRED_VETERAN",
        "Scarred Veteran",
        CardKind.FIGHTER,
        3,
        might=2,
        endurance=6,
        abilities=[_ab(Trigger.ON_DAMAGED, EffectType.MIGHT_MOD, TargetType.SELF, 1)],
        rarity=Rarity.UNCOMMON,
        flavor="He counts his scars aloud. You are about to hear the next number.",
    ),
    _card(
        "HORNET_HERMIT",
        "Hornet Hermit",
        CardKind.FIGHTER,
        3,
        might=1,
        endurance=5,
        abilities=[_ab(Trigger.ON_DAMAGED, EffectType.DAMAGE, TargetType.ALL_ENEMY_FIGHTERS, 1)],
        rarity=Rarity.UNCOMMON,
        flavor="The hermit is harmless. The coat is not a coat.",
    ),
    _card(
        "CHOIR_NOVICE",
        "Choir Novice",
        CardKind.FIGHTER,
        2,
        might=1,
        endurance=5,
        abilities=[_ab(Trigger.ON_HEALED, EffectType.DRAW, TargetType.SELF_VITALITY, 1)],
        flavor="Every mended bone gets its own verse.",
    ),
    _card(
        "SUNLIT_ABBESS",
        "Sunlit Abbess",
        CardKind.FIGHTER,
        4,
        might=3,
        endurance=6,
        abilities=[_ab(Trigger.ON_HEALED, EffectType.MIGHT_MOD, TargetType.ALL_ALLY_FIGHTERS, 1)],
        rarity=Rarity.RARE,
        flavor="When she rises, the whole line remembers how to stand.",
    ),
    _card(
        "CAMP_BROTH",
        "Camp Broth",
        CardKind.TRICK,
        1,
        abilities=[_ab(Trigger.ON_PLAY, EffectType.HEAL, TargetType.ALL_ALLY_FIGHTERS, 2)],
        flavor="Mostly onions. Nobody has ever complained.",
    ),
]
