"""Ashen Echoes expansion cards for the Talewyrd Core set (24 cards)."""

from __future__ import annotations

from backend.engine.cards.base_card_builders import ability as _ab
from backend.engine.cards.base_card_builders import base_card as _card
from backend.engine.cards.models import (
    CardDefinition,
    CardKind,
    DicePrice,
    DiscardPile,
    DiscardScaling,
    EffectType,
    Rarity,
    TargetType,
    Trigger,
)


def _per(cards: int, pile: DiscardPile = DiscardPile.OWN) -> DiscardScaling:
    return DiscardScaling(pile=pile, cards=cards)


ECHOES_CARDS: list[CardDefinition] = [
    # --- Fighters (17) ---
    _card(
        "SOOT_WAIF",
        "Soot Waif",
        CardKind.FIGHTER,
        1,
        might=1,
        endurance=2,
        abilities=[_ab(Trigger.ON_FALL, EffectType.DRAW, TargetType.SELF_VITALITY, 1)],
        flavor="Leaves nothing behind except a scrap of parchment.",
    ),
    _card(
        "BONE_TICK",
        "Bone Tick",
        CardKind.FIGHTER,
        1,
        might=1,
        endurance=2,
        keywords=["ECHO"],
        flavor="Sweep it out the door and it rattles back under the sill.",
    ),
    _card(
        "DUST_BELL",
        "Dust Bell",
        CardKind.FIGHTER,
        1,
        might=1,
        endurance=2,
        abilities=[_ab(Trigger.ON_FALL, EffectType.DAMAGE, TargetType.ENEMY_VITALITY, 2)],
        flavor="Quiet until it hits the floor.",
    ),
    _card(
        "CRYPT_ARCHIVIST",
        "Crypt Archivist",
        CardKind.FIGHTER,
        2,
        might=2,
        endurance=3,
        abilities=[
            _ab(Trigger.ON_PLAY, EffectType.DRAW, TargetType.SELF_VITALITY, 1, per_discard=_per(4))
        ],
        flavor="She files the fallen faster than the living.",
    ),
    _card(
        "ASH_MOURNER",
        "Ash Mourner",
        CardKind.FIGHTER,
        2,
        might=2,
        endurance=3,
        keywords=["ECHO"],
        abilities=[_ab(Trigger.ON_FALL, EffectType.HEAL, TargetType.SELF_VITALITY, 2)],
        rarity=Rarity.UNCOMMON,
        flavor="Her veil smells of cold candles and cedar.",
    ),
    _card(
        "RELIC_PICKER",
        "Relic Picker",
        CardKind.FIGHTER,
        2,
        might=2,
        endurance=2,
        abilities=[_ab(Trigger.ON_FALL, EffectType.EMBER, TargetType.SELF_VITALITY, 1)],
        flavor="He always stashes one spare coal inside his boot.",
    ),
    _card(
        "WAX_GHOUL",
        "Wax Ghoul",
        CardKind.FIGHTER,
        2,
        might=1,
        endurance=3,
        abilities=[
            _ab(Trigger.ON_PLAY, EffectType.BREAK_SEAL, TargetType.ENEMY_SEAL, 1),
            _ab(Trigger.ON_FALL, EffectType.HEAL, TargetType.SELF_VITALITY, 1),
        ],
        flavor="Melts right across carefully drawn chalk circles.",
    ),
    _card(
        "SHROUD_WALKER",
        "Shroud Walker",
        CardKind.FIGHTER,
        2,
        might=2,
        endurance=2,
        keywords=["SWIFT"],
        abilities=[
            _ab(Trigger.ON_FALL, EffectType.DAMAGE, TargetType.OPPOSITE_FIGHTER, 2),
        ],
        rarity=Rarity.UNCOMMON,
        flavor="Even its last breath cuts like winter fog.",
    ),
    _card(
        "GRAVE_RAVEN",
        "Grave Raven",
        CardKind.FIGHTER,
        2,
        might=2,
        endurance=2,
        keywords=["SOARING"],
        abilities=[_ab(Trigger.ON_FALL, EffectType.DRAW, TargetType.SELF_VITALITY, 1)],
        flavor="It drops one dark feather before vanishing into the mist.",
    ),
    _card(
        "CENSER_ACOLYTE",
        "Censer Acolyte",
        CardKind.FIGHTER,
        3,
        might=2,
        endurance=4,
        abilities=[
            _ab(
                Trigger.ON_PLAY,
                EffectType.HEAL,
                TargetType.SELF_VITALITY,
                1,
                per_discard=_per(2),
            )
        ],
        rarity=Rarity.UNCOMMON,
        flavor="Every burnt name adds another wisp of sweet smoke.",
    ),
    _card(
        "LANTERN_SHADE",
        "Lantern Shade",
        CardKind.FIGHTER,
        3,
        might=3,
        endurance=3,
        keywords=["ECHO", "SWIFT"],
        rarity=Rarity.UNCOMMON,
        flavor="First you chase its glow, then you wonder where it went.",
    ),
    _card(
        "TOMB_WATCHMAN",
        "Tomb Watchman",
        CardKind.FIGHTER,
        3,
        might=2,
        endurance=5,
        keywords=["WARDEN"],
        abilities=[_ab(Trigger.ON_FALL, EffectType.HEAL, TargetType.ALL_ALLY_FIGHTERS, 2)],
        flavor="He keeps the lantern burning for whoever takes the next shift.",
    ),
    _card(
        "CHARNEL_HOUND",
        "Charnel Hound",
        CardKind.FIGHTER,
        3,
        might=3,
        endurance=3,
        abilities=[
            _ab(
                Trigger.ON_ATTACK,
                EffectType.DAMAGE,
                TargetType.ENEMY_VITALITY,
                1,
                per_discard=_per(3, DiscardPile.ENEMY),
            )
        ],
        rarity=Rarity.UNCOMMON,
        flavor="It sniffs out every mistake already lying in the dirt.",
    ),
    _card(
        "DUST_CANTOR",
        "Dust Cantor",
        CardKind.FIGHTER,
        3,
        might=3,
        endurance=4,
        abilities=[
            _ab(Trigger.ON_SACRIFICE, EffectType.DRAW, TargetType.SELF_VITALITY, 1, dice=1),
            _ab(Trigger.ON_FALL, EffectType.DAMAGE, TargetType.ALL_ENEMY_FIGHTERS, 1),
        ],
        rarity=Rarity.RARE,
        flavor="Her final note rattles the shutters three streets away.",
    ),
    _card(
        "VAULT_REVENANT",
        "Vault Revenant",
        CardKind.FIGHTER,
        4,
        might=4,
        endurance=4,
        keywords=["ECHO", "TOUGH:1"],
        rarity=Rarity.RARE,
        flavor="Locked away twice, and still complaining about the draft.",
    ),
    _card(
        "BELL_OF_BONES",
        "Bone Bellringer",
        CardKind.FIGHTER,
        4,
        might=3,
        endurance=5,
        abilities=[
            _ab(Trigger.ON_PLAY, EffectType.DAMAGE, TargetType.ALL_ENEMY_FIGHTERS, 1),
            _ab(Trigger.ON_FALL, EffectType.DAMAGE, TargetType.ALL_ENEMY_FIGHTERS, 2),
        ],
        rarity=Rarity.RARE,
        flavor="He tolls once when he enters and louder when he leaves.",
    ),
    _card(
        "CRYPT_SOVEREIGN",
        "Crypt Sovereign",
        CardKind.FIGHTER,
        5,
        might=4,
        endurance=5,
        keywords=["ECHO", "WARDEN"],
        abilities=[
            _ab(
                Trigger.ON_FALL,
                EffectType.DAMAGE,
                TargetType.ENEMY_VITALITY,
                1,
                per_discard=_per(2),
            )
        ],
        rarity=Rarity.LEGENDARY,
        flavor="Even her shadow refuses to sign the final ledger.",
    ),
    # --- Tricks (5) ---
    _card(
        "GRAVE_WHISPER",
        "Grave Whisper",
        CardKind.TRICK,
        0,
        abilities=[
            _ab(Trigger.ON_PLAY, EffectType.HEAL, TargetType.SELF_VITALITY, 1, per_discard=_per(2))
        ],
        flavor="Old advice still keeps a cool head.",
    ),
    _card(
        "ASH_SIPHON",
        "Ash Siphon",
        CardKind.TRICK,
        1,
        abilities=[
            _ab(Trigger.ON_PLAY, EffectType.DAMAGE, TargetType.ENEMY_FIGHTER, 1),
            _ab(Trigger.ON_PLAY, EffectType.DRAW, TargetType.SELF_VITALITY, 1),
        ],
        flavor="Steal a breath from the fray and turn it into a plan.",
    ),
    _card(
        "SEAL_BREAKER_RITE",
        "Chalk Eraser",
        CardKind.TRICK,
        1,
        abilities=[
            _ab(Trigger.ON_PLAY, EffectType.BREAK_SEAL, TargetType.ENEMY_SEAL, 1),
            _ab(Trigger.ON_PLAY, EffectType.HEAL, TargetType.SELF_VITALITY, 2),
        ],
        flavor="One wet sleeve ruins a whole week of runes.",
    ),
    _card(
        "FUNERAL_TOLL",
        "Funeral Toll",
        CardKind.TRICK,
        2,
        abilities=[
            _ab(
                Trigger.ON_PLAY,
                EffectType.DAMAGE,
                TargetType.ENEMY_VITALITY,
                1,
                per_discard=_per(2),
            ),
            _ab(Trigger.ON_PLAY, EffectType.DRAW, TargetType.SELF_VITALITY, 1),
        ],
        rarity=Rarity.UNCOMMON,
        flavor="Every fallen friend adds a deeper note to the chime.",
    ),
    _card(
        "OSSUARY_DECREE",
        "Ossuary Decree",
        CardKind.TRICK,
        3,
        price=DicePrice(count=1),
        abilities=[
            _ab(Trigger.ON_PLAY, EffectType.DESTROY, TargetType.ENEMY_FIGHTER, 1),
            _ab(Trigger.ON_PLAY, EffectType.HEAL, TargetType.SELF_VITALITY, 2),
        ],
        rarity=Rarity.RARE,
        flavor="Signed in soot, sealed in wax, never appealed.",
    ),
    # --- Seals (2) ---
    _card(
        "SEAL_OF_MEMORY",
        "Seal of Memory",
        CardKind.SEAL,
        2,
        duration=4,
        abilities=[_ab(Trigger.ON_TURN_START, EffectType.DRAW, TargetType.SELF_VITALITY, 1)],
        rarity=Rarity.UNCOMMON,
        flavor="What is written in ash still stays readable until dawn.",
    ),
    _card(
        "SEAL_OF_ASH_CHOIR",
        "Seal of the Choir",
        CardKind.SEAL,
        2,
        duration=3,
        abilities=[
            _ab(
                Trigger.ON_TURN_END,
                EffectType.DAMAGE,
                TargetType.ENEMY_VITALITY,
                1,
                per_discard=_per(4),
            )
        ],
        rarity=Rarity.RARE,
        flavor="The louder the graveyard grows, the harder the song hits.",
    ),
]
