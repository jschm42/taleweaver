"""A failed check blocks what depended on it.

Pass 1 reports the check and the state changes of its success in one answer, before the die is
rolled. After a failure the changes named in ``affects`` are taken out again; without (known)
names every gain of the message is. Costs stay: time, stamina, used items, conditions.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from backend.engine.checks.core import NARROW, CheckOutcome

NARROW_STAMINA_COST = 10

_GAIN_LISTS = (
    "moved_entities",
    "new_inventory_items",
    "updated_inventory_items",
    "spawned_items",
    "deleted_entities",
    "discovered_entity_ids",
    "triggered_soft_rule_ids",
    "new_world_memories",
    "npc_memories",
)
_VITALS = ("hp_change", "stamina_change", "mana_change")
# What an update may still tell after a failure: where an NPC stands and how it looks.
_HARMLESS_UPDATE_FIELDS = frozenset({"entity_id", "notes", "spatial_position"})


def _ids(entry: Any) -> set[str]:
    """Every ID a reported change is about."""
    if isinstance(entry, str):
        return {entry.strip().upper()}
    names = ("entity_id", "id", "item_id", "npc_id", "from_scene_id", "to_scene_id")
    return {str(getattr(entry, n, None) or "").strip().upper() for n in names} - {""}


def _without(entries: list[Any] | None, affected: set[str] | None) -> list[Any] | None:
    if not entries or affected is None:
        return None
    return [entry for entry in entries if not _ids(entry) & affected] or None


def reported_ids(event: Any) -> set[str]:
    """Every ID the event changes something about."""
    reported: set[str] = {str(event.new_scene_id or "").strip().upper()}
    for field in (*_GAIN_LISTS, "updated_exits", "updated_entities"):
        for entry in getattr(event, field, None) or []:
            reported |= _ids(entry)
    return reported - {""}


def _known(event: Any, affects: Iterable[Any] | None) -> set[str] | None:
    """The named IDs that occur in the event; None means "everything"."""
    named = {str(i).strip().upper() for i in affects or () if str(i or "").strip()}
    return named & reported_ids(event) or None


def _harmless(update: Any) -> Any | None:
    fields = update.model_dump(include=set(_HARMLESS_UPDATE_FIELDS), exclude_none=True)
    return type(update).model_validate(fields) if len(fields) > 1 else None


def _strip_updates(event: Any, affected: set[str] | None) -> None:
    updates = [
        _harmless(update) if affected is None or _ids(update) & affected else update
        for update in event.updated_entities or []
    ]
    event.updated_entities = [update for update in updates if update] or None


def block_gains(event: Any, affects: Iterable[Any] | None) -> None:
    """Takes the outcome of the failed attempt out of the event."""
    affected = _known(event, affects)
    for field in _GAIN_LISTS:
        setattr(event, field, _without(getattr(event, field), affected))
    # Locking a door behind oneself is no gain; opening one is.
    exits = event.updated_exits or []
    opened = _without([e for e in exits if not e.is_locked], affected) or []
    event.updated_exits = [*(e for e in exits if e.is_locked), *opened] or None
    _strip_updates(event, affected)
    if affected is None or str(event.new_scene_id or "").strip().upper() in affected:
        event.new_scene_id = None
        event.exit_label = None
    # What the hero did to provoke somebody still happened.
    provoked = [r for r in event.npc_reactions or [] if r.kind != "favour"]
    event.npc_reactions = provoked or None
    if affected is None:
        for vital in _VITALS:
            setattr(event, vital, min(0, getattr(event, vital)))
        event.combination_intent = False
    # Progress never comes from a message whose check failed.
    event.completed_quest_ids = None
    event.earned_award_keys = None
    event.sequence_completed = False
    event.game_completed = False


def _costs_stamina(outcome: CheckOutcome) -> bool:
    """Talking does not tire anybody out; everything else does."""
    return outcome.grade == NARROW and outcome.odds.stat != "charisma"


def pay_narrow_price(avatar: Any, outcome: CheckOutcome) -> list[str]:
    """Takes the default price of a narrow success outside a turn; returns the notes about it."""
    cost = min(NARROW_STAMINA_COST, avatar.stamina or 0) if _costs_stamina(outcome) else 0
    if not cost:
        return []
    avatar.stamina -= cost
    return [f"It was a close call: -{cost} stamina."]


def apply_outcome(
    event: Any, outcome: CheckOutcome, affects: Iterable[Any] | None, *, paid: bool = False
) -> None:
    """What the grade means for the reported changes and the draft of the narration.

    ``paid``: a narrow success already cost something else (an NPC's attitude).
    """
    if outcome.success:
        if _costs_stamina(outcome) and not paid:
            event.stamina_change = min(event.stamina_change, -NARROW_STAMINA_COST)
        return
    block_gains(event, affects)
    # The draft was written before the roll and tells of a success.
    event.narrative_description = f"The attempt fails: {outcome.reason or 'the check failed'}."
