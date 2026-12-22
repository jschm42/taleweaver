"""AI single-card draft generation and normalization for Talewyrd."""

from __future__ import annotations

import logging
import re
from typing import Optional

from pydantic import BaseModel, Field

from backend.engine.cards.art import card_motif
from backend.engine.cards.art_prompts import ART_PROMPT_RULES, clip_art_prompt
from backend.engine.cards.card_content import sacrifice_problem
from backend.engine.cards.models import (
    HIGHEST_FACE,
    MAX_DISCARD_STEP,
    MAX_EMBER,
    MAX_SACRIFICE_DICE,
    VALUED_KEYWORDS,
    AbilityBlock,
    CardDefinition,
    CardKind,
    DicePrice,
    DiscardPile,
    DiscardScaling,
    EffectType,
    Rarity,
    TargetType,
    Trigger,
    parse_keyword,
)
from backend.engine.cards.rules_text import render_rules_text
from backend.engine.world.section_context import clip

logger = logging.getLogger(__name__)

MAX_CARD_PROMPT_LENGTH = 1500
MAX_CARD_IDEA_LENGTH = 500
MAX_CARD_ID_LENGTH = 64
MAX_DRAFT_KEYWORDS = 4
MAX_DRAFT_ABILITIES = 3
_ID_RE = re.compile(r"[^A-Z0-9]+")


class DiscardScalingDraftSchema(BaseModel):
    """A discard pile that sets the strength of an ability, as the small model writes it."""

    pile: DiscardPile = Field(..., description="OWN or ENEMY discard pile.")
    cards: int = Field(..., description="The amount counts once per this many cards (1-5).")

    model_config = {"extra": "forbid"}


class CardAbilityDraftSchema(BaseModel):
    """Structured ability block emitted by the small model."""

    trigger: Trigger
    effect: EffectType
    target: TargetType
    amount: int = 1
    keyword: Optional[str] = Field(
        default=None,
        description="Required only for GRANT_KEYWORD, e.g. 'SWIFT', 'TOUGH:1' or 'THORNS:1'.",
    )
    die_min: Optional[int] = Field(
        default=None,
        description="Optional minimum die value (1-6) required for this ability.",
    )
    die_exact: Optional[int] = Field(
        default=None,
        description="Optional exact die value (1-6) required for this ability.",
    )
    pair: bool = Field(
        default=False,
        description="True when the ability requires rolling a pair of matching dice.",
    )
    dice_cost: Optional[int] = Field(
        default=None,
        description="Required only for ON_SACRIFICE: dice given up for the effect (1-3).",
    )
    per_discard: Optional[DiscardScalingDraftSchema] = Field(
        default=None,
        description="Optional: the amount counts once per N cards in a discard pile.",
    )

    model_config = {"extra": "forbid"}


class DicePriceDraftSchema(BaseModel):
    """Rolled dice the card costs, as the small model writes them."""

    count: int = Field(..., description="Number of dice (1-3).")
    die_min: Optional[int] = Field(
        default=None, description="Every die must show at least this value (2-6), or null."
    )
    die_exact: Optional[int] = Field(
        default=None, description="Every die must show exactly this value (1-6), or null."
    )
    matching: bool = Field(
        default=False,
        description="When count is 2 or 3, all spent dice must show the same face (any pair/triple).",
    )

    model_config = {"extra": "forbid"}


class CardDraftSchema(BaseModel):
    """Structured single-card draft returned by the LLM before persistence."""

    name: str = Field(..., description="Short evocative card name (2-30 chars).")
    kind: CardKind = Field(..., description="FIGHTER, TRICK, or SEAL.")
    cost: int = Field(..., description="Ember cost between 0 and 7.")
    dice_price: Optional[DicePriceDraftSchema] = Field(
        default=None,
        description="Dice given up to play the card, on top of the Ember; null for most cards.",
    )
    might: int = Field(default=0, description="Fighter attack (0-20). Always 0 for TRICK/SEAL.")
    endurance: int = Field(default=0, description="Fighter health (1-30). Always 0 for TRICK/SEAL.")
    duration: Optional[int] = Field(
        default=None, description="SEAL duration in turns (1-10), or null for permanent."
    )
    keywords: list[str] = Field(
        default_factory=list,
        description=(
            "0-4 tags from SWIFT, WARDEN, BREAKTHROUGH, TOUGH:N, LUCKY, ECHO, SPARK:N, TWIN, "
            "SLUGGISH, THORNS:N, WALL:N, RANGED, SOARING, SKYWATCH."
        ),
    )
    abilities: list[CardAbilityDraftSchema] = Field(
        default_factory=list,
        description="0-3 fixed effect building blocks matching Talewyrd rules.",
    )
    flavor: str = Field(default="", description="One atmospheric sentence of flavor text.")
    rarity: Rarity = Field(default=Rarity.COMMON, description="COMMON, UNCOMMON, RARE, LEGENDARY.")
    image_prompt: str = Field(
        default="",
        description=(
            "English prompt for vertical 2:3 fantasy art: one vivid motif with simple camera "
            "framing, a varied fitting setting behind it (avoid generic towers/hills), and a "
            "specific light/color mood, 24 to 38 words."
        ),
    )

    model_config = {"extra": "forbid"}


CARD_SYSTEM_PROMPT = (
    "You design original single cards for TaleClash, a fantasy card and dice game.\n"
    "Keep every requirement stated by the player; invent fitting details for the rest.\n"
    "Allowed card kinds: FIGHTER (stays on a path with might and endurance), "
    "TRICK (one-off effect, might=0, endurance=0), SEAL (persists for duration turns or "
    "permanent null, might=0, endurance=0).\n"
    "Allowed rarities: COMMON, UNCOMMON, RARE, LEGENDARY.\n"
    "Allowed keywords (max 4): SWIFT, WARDEN, BREAKTHROUGH, TOUGH:N, LUCKY, ECHO, SPARK:N, TWIN, "
    "SLUGGISH, THORNS:N, WALL:N, RANGED, SOARING, SKYWATCH.\n"
    "An attacked fighter strikes back with its might at the same moment, so both may fall. RANGED "
    "attacks without that strike back. SOARING flies over the fighter opposite and hits Vitality; "
    "only a fighter with SOARING or SKYWATCH stops it.\n"
    "Fighters attack every turn with their might; a die adds to it. SLUGGISH is a drawback for big "
    "fighters: they only attack with a die.\n"
    "THORNS:N deals N damage to every fighter that attacks this one. WALL:N takes N off every hit, "
    "but at least 1 damage gets through; keep N at 1 or 2.\n"
    "A growing fighter has ON_SACRIFICE with dice_cost 1, target SELF and either MIGHT_MOD amount 1 "
    "or GRANT_KEYWORD THORNS:1 / WALL:1: it takes any number of dice per round and keeps the bonus.\n"
    "Allowed ability triggers: ON_PLAY, ON_DIE_ASSIGNED, ON_ATTACK, ON_FALL, ON_DAMAGED, ON_HEALED, "
    "ON_TURN_START, ON_TURN_END, ON_STAR_ROLLED, ON_SACRIFICE.\n"
    "ON_DAMAGED and ON_HEALED are reactions, for fighters only: once per round, when the fighter "
    "survives damage or regains lost endurance. Give a fighter that reacts to damage high "
    "endurance.\n"
    "ON_SACRIFICE is for fighters only: once per round the owner gives up dice_cost rolled dice "
    "(1-3) for the effect. The faces do not matter, so set no die condition and never use DIE_MOD. "
    "Make it as strong as its price: 1 die = useful, 2 dice = strong, 3 dice = game-changing.\n"
    "dice_price is an optional special of strong cards of any kind: to play the card its owner "
    "also gives up count rolled dice (1-3), any faces, matching faces (matching: true for a pair "
    "or triple), or only certain ones (die_exact, e.g. two "
    "sixes, or die_min). The rarer the dice, the stronger the card may be.\n"
    "Allowed ability effects: DAMAGE, HEAL, DRAW, EMBER, REROLL, DIE_MOD, MIGHT_MOD, "
    "GRANT_KEYWORD, RETURN_TO_HAND, DESTROY, BREAK_SEAL.\n"
    "DESTROY removes one fighter whatever its endurance; it belongs on rare, expensive cards, best "
    "with a dice_price. BREAK_SEAL (target ENEMY_SEAL) discards one enemy seal; often there is none, "
    "so give such a card a second use.\n"
    "per_discard makes DAMAGE, HEAL, DRAW, EMBER or MIGHT_MOD as strong as a discard pile is high: "
    "the amount counts once for every N cards in the OWN or ENEMY pile. A pile holds about 4 cards "
    "in the middle of a duel, so use amount 1 and N from 1 to 3. Use it only for such a theme.\n"
    "Allowed targets: SELF, SELF_VITALITY, ENEMY_VITALITY, OPPOSITE_FIGHTER, ENEMY_FIGHTER, "
    "ALLY_FIGHTER, ALL_ENEMY_FIGHTERS, ALL_ALLY_FIGHTERS, RANDOM_ENEMY_FIGHTER, ASSIGNED_DIE, "
    "ENEMY_SEAL.\n"
    "Balance point budget: budget = 3 + 3 * cost + (1 if LEGENDARY else 0), "
    "plus 2 per die of dice_price, about 4 per die when it must show one exact value. "
    "Ember cost must be 0..7. The points are might * 1.4 + endurance plus keywords and abilities. "
    "A typical FIGHTER uses about 70 percent of its budget, a TRICK about half, a SEAL about a third; "
    "stay near that. Endurance is easily too high: about 2 to 3 at cost 1, 3 to 4 at cost 2 or 3 "
    "and 4 to 6 at cost 4 or 5, less with TOUGH, WALL or WARDEN.\n"
    f"Write image_prompt in English for a low-cost image model that gets confused by detail: "
    f"{ART_PROMPT_RULES}."
)

CARD_IDEA_SYSTEM_PROMPT = (
    "You help players brainstorm a single card for TaleClash, a fantasy card and dice game. "
    "Respond with ONLY the card concept in 1-3 short sentences describing its theme, role, "
    "dice/ability hook, and visual mood. No headings, no lists, no quotes."
)


def build_card_prompt(
    description: str,
    *,
    name: str = "",
    kind: Optional[CardKind] = None,
    min_cost: int = 0,
    max_cost: int = MAX_EMBER,
    rarity: Optional[Rarity] = None,
) -> str:
    low = max(0, min(MAX_EMBER, min_cost))
    high = max(low, min(MAX_EMBER, max_cost))
    constraints = [f"Cost range: {low} to {high} Ember."]
    if name.strip():
        constraints.append(f"Keep the card name: {name.strip()}.")
    if kind is not None:
        constraints.append(f"Required card kind: {kind.value}.")
    if rarity is not None:
        constraints.append(f"Required rarity: {rarity.value}.")
    body = clip(description, MAX_CARD_PROMPT_LENGTH) or "Invent an original memorable card."
    return "\n".join(constraints) + f"\n\nPLAYER DESCRIPTION:\n{body}"


def build_card_idea_prompt(
    current: str = "",
    *,
    name: str = "",
    kind: Optional[CardKind] = None,
    rarity: Optional[Rarity] = None,
) -> str:
    hints: list[str] = []
    if name.strip():
        hints.append(f"Name: {name.strip()}.")
    if kind is not None:
        hints.append(f"Kind: {kind.value}.")
    if rarity is not None:
        hints.append(f"Rarity: {rarity.value}.")
    body = clip(current, MAX_CARD_PROMPT_LENGTH)
    task = (
        f"Improve and enrich this card idea:\n{body}"
        if body
        else "Invent one original, flavorful TaleClash card idea."
    )
    if not hints:
        return task
    return "\n".join(hints) + f"\n\n{task}"


def card_art_description(card: CardDefinition) -> str:
    """What the image prompt helper needs to know about a card."""
    motif = card_motif(card.kind)
    return f"{motif}. Flavor text: {card.flavor}" if card.flavor else motif


def clean_card_idea(text: str) -> str:
    cleaned = (text or "").strip().strip("`").strip().strip('"').strip()
    return cleaned[:MAX_CARD_IDEA_LENGTH]


def slugify_card_id(name: str, existing_ids: set[str]) -> str:
    """Derive a unique uppercase identifier ``[A-Z0-9_]`` from a card name."""
    raw = _ID_RE.sub("_", (name or "").upper()).strip("_")
    base = (raw or "CUSTOM_CARD")[: MAX_CARD_ID_LENGTH - 6].strip("_") or "CUSTOM_CARD"
    if base not in existing_ids:
        return base
    suffix = 2
    while f"{base}_{suffix}" in existing_ids:
        suffix += 1
    return f"{base}_{suffix}"


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def _sanitize_keywords(raw_keywords: list[str]) -> list[str]:
    clean: list[str] = []
    seen: set[str] = set()
    for raw in raw_keywords:
        if len(clean) >= MAX_DRAFT_KEYWORDS:
            break
        try:
            kw, val = parse_keyword(raw)
        except (ValueError, KeyError) as exc:
            logger.debug("Skipping invalid generated keyword %r: %s", raw, exc)
            continue
        if kw.value in seen:
            continue
        seen.add(kw.value)
        is_valued = kw in VALUED_KEYWORDS
        clean.append(f"{kw.value}:{_clamp(val, 1, 5)}" if is_valued else kw.value)
    return clean


def _sanitize_scaling(raw: Optional[DiscardScalingDraftSchema]) -> Optional[DiscardScaling]:
    if raw is None:
        return None
    return DiscardScaling(pile=raw.pile, cards=_clamp(raw.cards, 1, MAX_DISCARD_STEP))


def _sanitize_abilities(
    kind: CardKind, raw_abilities: list[CardAbilityDraftSchema]
) -> list[AbilityBlock]:
    blocks: list[AbilityBlock] = []
    for item in raw_abilities:
        if len(blocks) >= MAX_DRAFT_ABILITIES:
            break
        keyword: Optional[str] = None
        if item.effect is EffectType.GRANT_KEYWORD:
            sanitized = _sanitize_keywords([item.keyword] if item.keyword else [])
            if not sanitized:
                continue
            keyword = sanitized[0]
        die_min = _clamp(item.die_min, 1, HIGHEST_FACE) if item.die_min is not None else None
        die_exact = _clamp(item.die_exact, 1, HIGHEST_FACE) if item.die_exact is not None else None
        block = AbilityBlock(
            trigger=item.trigger,
            effect=item.effect,
            target=item.target,
            amount=_clamp(item.amount, -10, 20),
            keyword=keyword,
            die_min=die_min,
            die_exact=die_exact,
            pair=bool(item.pair),
            dice_cost=_clamp(item.dice_cost or 1, 1, MAX_SACRIFICE_DICE),
            per_discard=_sanitize_scaling(item.per_discard),
        )
        problem = sacrifice_problem(kind, block)
        if problem:
            logger.debug("Skipping generated ability: %s", problem)
            continue
        blocks.append(block)
    return blocks


def _sanitize_dice_price(raw: Optional[DicePriceDraftSchema]) -> Optional[DicePrice]:
    if raw is None or raw.count < 1:
        return None
    return DicePrice(
        count=min(raw.count, MAX_SACRIFICE_DICE),
        die_min=_clamp(raw.die_min, 2, HIGHEST_FACE) if raw.die_min and raw.die_min > 1 else None,
        die_exact=_clamp(raw.die_exact, 1, HIGHEST_FACE) if raw.die_exact else None,
        matching=raw.matching,
    )


def normalize_card_draft(draft: CardDraftSchema, *, set_id: str = "OWN") -> CardDefinition:
    """Clamp and normalize an LLM card draft into a valid Talewyrd CardDefinition."""
    name = (draft.name or "").strip()[:80] or "Unnamed Card"
    cost = _clamp(draft.cost, 0, MAX_EMBER)
    is_fighter = draft.kind is CardKind.FIGHTER
    might = _clamp(draft.might, 0, 20) if is_fighter else 0
    endurance = _clamp(draft.endurance, 1, 30) if is_fighter else 0
    duration: Optional[int] = None
    if draft.kind is CardKind.SEAL and draft.duration is not None:
        duration = _clamp(draft.duration, 1, 10)
    card = CardDefinition(
        id=slugify_card_id(name, set()),
        set_id=(set_id or "OWN").strip()[:80] or "OWN",
        name=name,
        kind=draft.kind,
        cost=cost,
        dice_price=_sanitize_dice_price(draft.dice_price),
        might=might,
        endurance=endurance,
        duration=duration,
        keywords=_sanitize_keywords(draft.keywords),
        abilities=_sanitize_abilities(draft.kind, draft.abilities),
        flavor=(draft.flavor or "").strip()[:240],
        rarity=draft.rarity,
        origin="generated",
        version="1.0",
        image_prompt=clip_art_prompt(draft.image_prompt) or None,
    )
    card.rules_text = render_rules_text(card)
    return card
