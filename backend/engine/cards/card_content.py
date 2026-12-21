"""The editable content of a card and its normalization.

Shared by everything that brings a card into a player's collection: the designer and package
imports. ``rules_text`` is always rendered here, never taken from the input.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from backend.core.content_credits import LICENSE_URL_PATTERN
from backend.engine.cards.models import (
    MAX_EMBER,
    VALUED_KEYWORDS,
    AbilityBlock,
    BasedOn,
    CardDefinition,
    CardKind,
    DicePrice,
    EffectType,
    Rarity,
    TargetType,
    Trigger,
    parse_keyword,
)
from backend.engine.cards.rules_text import render_rules_text


class CardContentError(ValueError):
    """The card cannot be used as it is; the message is shown to the player."""


class CardContent(BaseModel):
    set_id: str = Field(default="OWN", max_length=80)
    name: str = Field(min_length=1, max_length=80)
    kind: CardKind
    cost: int = Field(ge=0, le=MAX_EMBER)
    dice_price: Optional[DicePrice] = None
    might: int = Field(default=0, ge=0, le=20)
    endurance: int = Field(default=0, ge=0, le=30)
    duration: Optional[int] = Field(default=None, ge=1, le=10)
    keywords: list[str] = Field(default_factory=list, max_length=8)
    abilities: list[AbilityBlock] = Field(default_factory=list, max_length=5)
    flavor: str = Field(default="", max_length=400)
    rarity: Rarity = Rarity.COMMON
    author: Optional[str] = Field(default=None, max_length=120)
    copyright: Optional[str] = Field(default=None, max_length=200)
    license: Optional[str] = Field(default=None, max_length=100)
    license_url: Optional[str] = Field(default=None, max_length=500, pattern=LICENSE_URL_PATTERN)
    version: str = Field(default="1.0", max_length=32)
    image_style: Optional[str] = Field(default=None, max_length=200)
    image_prompt: Optional[str] = Field(default=None, max_length=1500)
    based_on: Optional[BasedOn] = None


def normalize_keywords(raw_keywords: list[str]) -> list[str]:
    clean: list[str] = []
    seen: set[str] = set()
    for raw in raw_keywords:
        try:
            kw, val = parse_keyword(raw)
        except Exception as exc:
            raise CardContentError(f"Invalid keyword '{raw}'.") from exc
        if kw.value in seen:
            continue
        seen.add(kw.value)
        clean.append(f"{kw.value}:{val}" if kw in VALUED_KEYWORDS else kw.value)
    return clean


def sacrifice_problem(kind: CardKind, ability: AbilityBlock) -> Optional[str]:
    """Why a sacrifice ability cannot work on this card; None when it can."""
    if ability.trigger is not Trigger.ON_SACRIFICE:
        return None
    if kind is not CardKind.FIGHTER:
        return "Only fighters can have an ability that sacrifices dice."
    if ability.effect is EffectType.DIE_MOD or ability.target is TargetType.ASSIGNED_DIE:
        return "Sacrificed dice are gone, so the effect cannot change a die."
    return None


def _normalize_abilities(kind: CardKind, abilities: list[AbilityBlock]) -> list[AbilityBlock]:
    normalized: list[AbilityBlock] = []
    for ab in abilities:
        problem = sacrifice_problem(kind, ab)
        if problem:
            raise CardContentError(problem)
        keyword: Optional[str] = None
        if ab.effect is EffectType.GRANT_KEYWORD:
            if not ab.keyword or not ab.keyword.strip():
                raise CardContentError("GRANT_KEYWORD ability requires a keyword.")
            keyword = normalize_keywords([ab.keyword])[0]
        normalized.append(ab.model_copy(update={"keyword": keyword}))
    return normalized


def _text(value: Optional[str]) -> Optional[str]:
    return (value or "").strip() or None


def card_from_content(
    content: CardContent,
    card_id: str,
    *,
    origin: str = "own",
    image_url: Optional[str] = None,
) -> CardDefinition:
    """Builds the stored card; raises ``CardContentError`` when the content is not playable."""
    name = content.name.strip()
    if not name:
        raise CardContentError("Card name is required.")
    is_fighter = content.kind is CardKind.FIGHTER
    if is_fighter and content.endurance < 1:
        raise CardContentError("Fighters must have Endurance of at least 1.")
    card = CardDefinition(
        id=card_id,
        set_id=content.set_id.strip() or "OWN",
        name=name,
        kind=content.kind,
        cost=content.cost,
        dice_price=content.dice_price,
        might=content.might if is_fighter else 0,
        endurance=content.endurance if is_fighter else 0,
        duration=content.duration if content.kind is CardKind.SEAL else None,
        keywords=normalize_keywords(content.keywords),
        abilities=_normalize_abilities(content.kind, content.abilities),
        flavor=content.flavor.strip(),
        rarity=content.rarity,
        origin=origin,
        author=_text(content.author),
        copyright=_text(content.copyright),
        license=_text(content.license),
        license_url=_text(content.license_url),
        version=content.version.strip() or "1.0",
        image_style=_text(content.image_style),
        image_url=image_url,
        image_prompt=_text(content.image_prompt),
        based_on=content.based_on,
    )
    card.rules_text = render_rules_text(card)
    return card
