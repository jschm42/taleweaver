"""Giving items to NPCs: ``/give_items <npc> | <item>[, <item> ...]`` or typed ``give X to Y``.

The items leave the protagonist's inventory and go into the NPC's inventory, carried out of
sight like ``tw.npcs.give_item``. Afterwards the NPC's inline ``on_receive_item`` trigger runs
once for the whole batch, with the items in scope as ``received_items`` (list of dicts) and
``received_item_ids`` (list of IDs). The caller then chains a Game Master turn so the NPC
reacts in character (``GiveOutcome.reaction_prompt``).

A typed ``give <item> to <npc>`` only becomes this command when the NPC stands in the scene
and the player carries at least one of the named items; anything else ("give the guard a
nod") stays a normal Game Master turn.

Quest items (``metadata_json.quest_item``) are refused and stay in the inventory
(``backend.engine.rules.quest_items``).

Handovers that Pass 1 reports in ``given_items`` (the player gives an item in other words,
e.g. inside dialogue) use the same ``hand_over_and_trigger`` within the turn
(``handover_flow.py``); there the turn's own narration is the NPC's reaction.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm.attributes import flag_modified

from backend.engine.interaction.action_guard_flow import split_guarded_items
from backend.engine.interaction.container_put import pick_items, split_item_refs
from backend.engine.interaction.item_stack_flow import (
    entry_label,
    resolve_amounts,
    trigger_item,
)
from backend.engine.rules.item_stacks import split_amount
from backend.engine.rules.quest_items import quest_item_refusal, split_quest_items
from backend.engine.scripting.dialog import pending_dialog
from backend.engine.scripting.item_ops import INVENTORY_SCENE_ID
from backend.engine.scripting.item_transfer import ref_id
from backend.models.world_entity import WorldEntity

GIVE_USAGE = "Usage: /give <item> to <npc> (or /give_items <npc> | <item>[, <item> ...])"
_GIVE_PREFIX = re.compile(r"^\s*(?:/?give|i\s+give)\s+", re.I)
_ARTICLE = re.compile(r"^(?:the|a|an|my|some)\s+", re.I)


@dataclass
class GiveOutcome:
    """Events to stream and, after a successful handover, the prompt for the NPC's reaction."""

    events: list[tuple[str, str]] = field(default_factory=list)
    reaction_prompt: Optional[str] = None


def _strip_article(text: str) -> str:
    return _ARTICLE.sub("", text.strip()).strip()


def _item_label(entry: Any) -> str:
    return str(entry.get("name") or ref_id(entry)) if isinstance(entry, dict) else str(entry)


def _split_on_word(words: list[str], word: str) -> list[str]:
    """Splits at every inner ``word`` (case-insensitive); no regex, so no ReDoS on long input."""
    groups: list[list[str]] = [[]]
    last = len(words) - 1
    for position, current in enumerate(words):
        if 0 < position < last and current.lower() == word:
            groups.append([])
            continue
        groups[-1].append(current)
    return [" ".join(group) for group in groups]


def _parse_give_parts(user_msg: str) -> tuple[str, list[str]] | None:
    clean_msg = (user_msg or "").strip().rstrip(" .!")
    prefix_match = _GIVE_PREFIX.match(clean_msg)
    if not prefix_match:
        return None

    parts = _split_on_word(clean_msg[prefix_match.end() :].split(), "to")
    if len(parts) < 2:
        return None

    npc_hint = _strip_article(parts[-1].strip())
    items_part = " to ".join(parts[:-1]).strip()
    items_commas = ",".join(_split_on_word(items_part.split(), "and"))
    refs = [_strip_article(ref) for ref in items_commas.split(",") if _strip_article(ref)]
    if not npc_hint or not refs:
        return None
    return npc_hint, refs


async def typed_give_command(manager: Any, user_msg: str) -> Optional[str]:
    """``/give_items`` command for a typed "give X to Y", or None if it is no real handover."""
    parsed = _parse_give_parts(user_msg)
    if not parsed:
        return None
    npc_hint, refs = parsed
    npc = await manager._find_scene_npc_by_hint(npc_hint)
    if npc is None:
        return None
    carried = list(manager.avatar.inventory or [])
    names = [*refs, *(split_amount(ref)[0] for ref in refs)]
    picked, _missing = pick_items(carried, names, str(npc.id))
    if not picked:
        return None
    return f"/give_items {npc.id} | {', '.join(refs)}"


async def give_items_to_npc(manager: Any, args: str) -> GiveOutcome:
    """Hands inventory items to an NPC in the current scene and runs its receive trigger."""
    if "|" in args:
        npc_hint, _, item_part = (part.strip() for part in args.partition("|"))
        refs = split_item_refs(item_part)
    else:
        parsed = _parse_give_parts(f"give {args}")
        npc_hint, refs = parsed if parsed else ("", [])
    if not npc_hint or not refs:
        return GiveOutcome([("system", GIVE_USAGE)])

    npc = await manager._find_scene_npc_by_hint(npc_hint)
    if npc is None:
        return GiveOutcome([("system", f"There is nobody called '{npc_hint}' here.")])
    if manager._is_npc_defeated(npc):
        return GiveOutcome([("system", f"{npc.name} cannot take anything anymore.")])

    recruit_outcome = await _try_recruit_with_gift(manager, npc, refs)
    if recruit_outcome is not None:
        return recruit_outcome

    picked, missing, refusal = await _giftable_items(manager, refs, str(npc.id))
    if not picked:
        text = refusal or f"You don't carry {', '.join(missing)}."
        return GiveOutcome([await _say(manager, "system", text) if refusal else ("system", text)])

    notes: list[str] = []
    if refusal:
        notes.append(refusal)
    if missing:
        notes.append(f"You don't carry {', '.join(missing)}.")
    events = await hand_over_and_trigger(manager, npc, picked, notes)
    names = ", ".join(entry_label(e, manager.state.entity_states) for e in picked)
    reaction = None if pending_dialog(manager.state.entity_states) else _reaction_prompt(npc, names)
    return GiveOutcome(events, reaction)


async def _try_recruit_with_gift(
    manager: Any, npc: WorldEntity, refs: list[str]
) -> Optional[GiveOutcome]:
    from backend.engine.party.companion_recruit import (
        matching_recruit_item_id,
        recruit_with_item,
    )

    all_picked, _ = pick_items(list(manager.avatar.inventory or []), refs, str(npc.id))
    recruit_item = matching_recruit_item_id(manager, npc, [ref_id(e) for e in all_picked])
    if not recruit_item:
        return None
    return await recruit_with_item(manager, npc, recruit_item)


async def _giftable_items(
    manager: Any, refs: list[str], npc_id: str
) -> tuple[list[Any], list[str], str]:
    """(carried items to hand over, refs not carried, refusal line for kept/guarded items)."""
    refs, refusals = await resolve_amounts(manager, refs)
    picked, missing = pick_items(list(manager.avatar.inventory or []), refs, npc_id)
    picked, kept = await split_quest_items(manager.db, manager.state.session_id, picked)
    if kept:
        refusals.append(quest_item_refusal([_item_label(e) for e in kept]))
    picked, guard_refusals = await split_guarded_items(manager, picked, "transfer")
    refusals.extend(guard_refusals)
    return picked, missing, " ".join(refusals)


async def hand_over_and_trigger(
    manager: Any, npc: WorldEntity, picked: list[Any], notes: list[str] | None = None
) -> list[tuple[str, str]]:
    """Moves carried items into the NPC's inventory and runs its receive trigger.

    Returns the (role, text) messages to stream: the handover note, the extra ``notes``
    (e.g. items the player does not carry), then the trigger's output.
    """
    await _hand_over(manager, npc, picked)
    names = ", ".join(entry_label(e, manager.state.entity_states) for e in picked)
    events = [await _say(manager, "system", f"You give {names} to {npc.name}.")]
    for note in notes or []:
        events.append(await _say(manager, "system", note))
    events.extend(await _run_receive_trigger(manager, npc, picked))
    return events


def _reaction_prompt(npc: WorldEntity, names: str) -> str:
    return (
        f"[ITEM_GIVEN] The player just gave {names} to {npc.name} (ID {npc.id}). "
        f"The engine already moved the item(s) into {npc.name}'s inventory: do not add, remove "
        "or move them again. React as the Game Master: let "
        f"{npc.name} respond in character and apply any rules or consequences that now trigger."
    )


async def _hand_over(manager: Any, npc: WorldEntity, picked: list[Any]) -> None:
    picked_ids = {ref_id(e) for e in picked}
    manager.avatar.inventory = [
        e for e in (manager.avatar.inventory or []) if ref_id(e) not in picked_ids
    ]
    states = dict(manager.state.entity_states or {})
    npc_state = dict(states.get(npc.id) or {})
    held = npc_state.get("inventory")
    held = list(held) if isinstance(held, list) else list(npc.inventory or [])
    npc.inventory = [*held, *picked]
    npc_state["inventory"] = list(npc.inventory)
    states[npc.id] = npc_state
    for item_id in picked_ids:
        states[item_id] = await _carry_out_of_sight(manager, item_id, states.get(item_id))
    manager.state.entity_states = states
    flag_modified(manager.state, "entity_states")


async def _carry_out_of_sight(manager: Any, item_id: str, state: Any) -> dict[str, Any]:
    """The item's own row: held by an NPC, it lies in no scene and is hidden."""
    placement = {"current_scene_id": INVENTORY_SCENE_ID, "is_in_inventory": False}
    res = await manager.db.execute(
        select(WorldEntity).where(
            WorldEntity.session_id == manager.state.session_id,
            func.upper(WorldEntity.id) == item_id,
        )
    )
    entity = res.scalars().first()
    if entity is not None:
        entity.current_scene_id = INVENTORY_SCENE_ID
        entity.is_in_inventory = False
        entity.is_hidden = True
    return {**(state if isinstance(state, dict) else {}), **placement, "is_hidden": True}


async def _say(manager: Any, role: str, text: str) -> tuple[str, str]:
    await manager._save_chat_message(role, text)
    return role, text


async def _run_receive_trigger(
    manager: Any, npc: WorldEntity, picked: list[Any]
) -> list[tuple[str, str]]:
    meta = dict(npc.metadata_json or {})
    events: list[tuple[str, str]] = []
    code = str(meta.get("on_receive_item_script") or "").strip()
    if code:
        received = [trigger_item(e, manager.state.entity_states) for e in picked]
        scope = {
            "received_items": received,
            "received_item_ids": [str(e.get("id")) for e in received],
        }
        messages = await manager._execute_inline_script(
            code, "on_receive_item", str(npc.id), extra_scope=scope
        )
        events.extend((str(getattr(m, "role", "system")), str(m)) for m in messages)
    text = str(meta.get("on_receive_item_text") or "").strip()
    if text:
        events.append(await _say(manager, "system", text))
    return events
