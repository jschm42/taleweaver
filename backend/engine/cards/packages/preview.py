"""The import plan as the player sees it before confirming."""

from __future__ import annotations

import base64
import io
from typing import Any, Optional

from PIL import Image

from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.models import DeckDefinition
from backend.engine.cards.packages.content import PackageImage
from backend.engine.cards.packages.plan import (
    Collection,
    ImportPlan,
    PlannedCard,
    PlannedDeck,
    PlannedItem,
    Status,
    deck_entries,
)
from backend.engine.cards.packages.schema import PackageError
from backend.engine.cards.power import PowerRating
from backend.engine.cards.rules_text import evaluate_card_budget
from backend.engine.cards.validation import validate_deck

_THUMB_SIZE = (120, 180)


def _thumbnail(image: Optional[PackageImage], label: str) -> Optional[str]:
    """A small data URL: the images are not stored before the player confirms."""
    if image is None:
        return None
    try:
        with Image.open(io.BytesIO(image.data)) as source:
            source.draft("RGB", _THUMB_SIZE)
            small = source.convert("RGB")
    except Exception as exc:
        # The quick check of the reader does not notice every truncated file.
        raise PackageError(f"{label}: the image is damaged.") from exc
    small.thumbnail(_THUMB_SIZE)
    buffer = io.BytesIO()
    small.save(buffer, format="WEBP", quality=70)
    return f"data:image/webp;base64,{base64.b64encode(buffer.getvalue()).decode('ascii')}"


def _choice(item: PlannedItem) -> dict[str, Any]:
    return {
        "status": item.status.value,
        "options": [option.value for option in item.options],
        "default": item.default.value,
        "current_release": item.current_release,
    }


def _card(item: PlannedCard) -> dict[str, Any]:
    card = item.loaded.card
    return {
        **_choice(item),
        "card_id": card.id,
        "definition": card.model_dump(mode="json"),
        "thumbnail": _thumbnail(item.loaded.image, f"Card {card.id}"),
        "overpowered": evaluate_card_budget(card).rating is PowerRating.OVERPOWERED,
    }


def _deck(plan: ImportPlan, planned: PlannedDeck, collection: Collection) -> dict[str, Any]:
    ids = plan.card_ids(plan.actions())
    incoming = {ids[item.loaded.card.id]: item.loaded.card for item in plan.cards}
    definition = DeckDefinition(
        id="preview",
        name=plan.package.info.title.strip(),
        variant=planned.deck.variant,
        cards=deck_entries(planned.deck, ids),
    )
    return {
        **_choice(planned),
        "name": definition.name,
        "variant": definition.variant.value,
        "validation": validate_deck(definition, {**collection.catalog, **incoming}).model_dump(),
    }


def _core_cards(plan: ImportPlan) -> list[dict[str, Any]]:
    """The deck's core cards, which are not in the file, and what happens to their pictures."""
    package = plan.package
    entries = package.deck.cards if package.deck else []
    return [
        {
            "card_id": entry.card_id,
            "name": BASE_SET_CARDS[entry.card_id].name,
            "count": entry.count,
            "thumbnail": _thumbnail(
                package.core_pictures.get(entry.card_id), f"Card {entry.card_id}"
            ),
            "takes_picture": entry.card_id in plan.core_pictures,
        }
        for entry in entries
        if entry.base
    ]


def _warnings(plan: ImportPlan) -> list[str]:
    warnings = list(plan.package.warnings)
    for item in plan.cards:
        card = item.loaded.card
        if item.status is Status.NEW and item.new_id != card.id:
            warnings.append(
                f"You already have another card with the ID {card.id}. "
                f"'{card.name}' is added as {item.new_id}."
            )
    return warnings


def plan_preview(plan: ImportPlan, collection: Collection) -> dict[str, Any]:
    package = plan.package
    return {
        "kind": package.kind,
        "package": package.info.model_dump(mode="json", exclude={"cover"}),
        "cover": _thumbnail(package.cover, "Cover"),
        "cards": [_card(item) for item in plan.cards],
        "deck": _deck(plan, plan.deck, collection) if plan.deck else None,
        "core_cards": _core_cards(plan),
        "warnings": _warnings(plan),
    }


def needs_answer(preview: dict[str, Any]) -> bool:
    """True when the player has to decide something, or should know something first."""
    deck = preview["deck"]
    changing = [
        item
        for item in [*preview["cards"], *([deck] if deck else [])]
        if item["status"] != Status.SAME.value
    ]
    return bool(preview["warnings"]) or any(
        len(item["options"]) > 1
        or item.get("overpowered", False)
        or not item.get("validation", {"valid": True})["valid"]
        for item in changing
    )
