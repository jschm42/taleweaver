"""The attitude scale and the session's record of it (``entity_states["__attitudes__"]``).

An author gives an NPC a start value with ``metadata_json["attitude"]`` (-2 to 2, or a word such
as ``"wary"``). ``seed_attitudes`` copies it into the session, so everything later (checks,
prompts, scripts, cards) reads the record only: ``{NPC_ID: {"name", "value", "met", "spent"}}``.
An NPC without a start value has no attitude until a script gives it one.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from backend.engine.checks.core import BONUS_STEP, CheckBonus
from backend.engine.features.rules import rule_mode
from backend.engine.features.settings import OFF, feature_state
from backend.engine.rules.pool_npc import in_play

ATTITUDES_KEY = "__attitudes__"
ATTITUDE_FIELD = "attitude"
FEATURE_ID = "npc_attitude"
LOWEST, HIGHEST = -2, 2

LABELS: dict[int, str] = {-2: "hostile", -1: "wary", 0: "neutral", 1: "friendly", 2: "devoted"}
_BY_WORD = {word: value for value, word in LABELS.items()}


def clamp(value: int) -> int:
    return max(LOWEST, min(HIGHEST, value))


def authored_attitude(metadata: Any) -> int | None:
    """The start value in an NPC's metadata; None when the author set none."""
    raw = metadata.get(ATTITUDE_FIELD) if isinstance(metadata, Mapping) else None
    if raw is None or isinstance(raw, bool):
        return None
    word = str(raw).strip().lower()
    if word in _BY_WORD:
        return _BY_WORD[word]
    try:
        return clamp(int(float(word)))
    except (ValueError, OverflowError):
        return None


def store_attitude(metadata: dict[str, Any], raw: Any) -> None:
    """Writes an authored start value into an NPC's ``metadata_json`` (removes it when unset)."""
    value = authored_attitude({ATTITUDE_FIELD: raw})
    if value is None:
        metadata.pop(ATTITUDE_FIELD, None)
    else:
        metadata[ATTITUDE_FIELD] = value


def attitudes_enabled(adventure: Any) -> bool:
    """Attitudes belong to the rpg rules; NPCs with a start value are the content."""
    switched_off = feature_state(getattr(adventure, "features", None), FEATURE_ID) == OFF
    return rule_mode(adventure) == "rpg" and not switched_off


def _key(npc_id: Any) -> str:
    return str(npc_id or "").strip().upper()


def _all(entity_states: Any) -> dict[str, dict[str, Any]]:
    raw = entity_states.get(ATTITUDES_KEY) if isinstance(entity_states, Mapping) else None
    return raw if isinstance(raw, dict) else {}


def attitude_entry(entity_states: Any, npc_id: Any) -> dict[str, Any] | None:
    entry = _all(entity_states).get(_key(npc_id))
    return entry if isinstance(entry, dict) else None


def attitude_of(entity_states: Any, npc_id: Any) -> int | None:
    """The NPC's current attitude; None when it has none."""
    entry = attitude_entry(entity_states, npc_id)
    return clamp(int(entry.get("value") or 0)) if entry else None


def attitude_npc_id(entity_states: Any, name_or_id: Any) -> str:
    """The key of the NPC with this ID or name among those with an attitude; "" without one."""
    wanted = _key(name_or_id)
    if not wanted:
        return ""
    known = _all(entity_states)
    if wanted in known:
        return wanted
    named = [key for key, entry in known.items() if _key(entry.get("name")) == wanted]
    return named[0] if len(named) == 1 else ""


def write_attitude(entity_states: dict[str, Any], npc_id: Any, **fields: Any) -> None:
    """Updates an NPC's entry in place of the given dict (its nested dicts are replaced)."""
    key = _key(npc_id)
    if not key:
        return
    entry = {**(attitude_entry(entity_states, key) or {"value": 0}), **fields}
    entry["value"] = clamp(int(entry["value"]))
    entity_states[ATTITUDES_KEY] = {**_all(entity_states), key: entry}


def seed_attitudes(entity_states: dict[str, Any], entities: Iterable[Any]) -> bool:
    """Adds the start values of NPCs not in the record yet; True when something was added."""
    added = False
    for entity in in_play(entities):
        if str(entity.entity_type or "").upper() != "NPC":
            continue
        start = authored_attitude(entity.metadata_json)
        if start is None or attitude_entry(entity_states, entity.id) is not None:
            continue
        write_attitude(entity_states, entity.id, name=entity.name or "", value=start)
        added = True
    return added


def apply_attitude_ops(entity_states: dict[str, Any], ops: Any) -> None:
    """Replays ``ScriptChangeset.attitude_ops`` in place (every changeset applier)."""
    for op in ops or []:
        write_attitude(entity_states, op["npc_id"], **op["fields"])


def attitude_bonus(entity_states: Any, npc_id: Any) -> tuple[CheckBonus, ...]:
    """What the NPC's attitude does to a check aimed at it: one bonus step per level."""
    value = attitude_of(entity_states, npc_id)
    if not value:
        return ()
    name = str((attitude_entry(entity_states, npc_id) or {}).get("name") or npc_id)
    return (CheckBonus(f"{name} is {LABELS[value]}", value * BONUS_STEP),)


def change_note(name: str, before: int, after: int, reason: str = "") -> str:
    """The player's note about a changed attitude; empty when nothing changed."""
    if before == after:
        return ""
    why = f" ({reason})" if reason else ""
    return f"**{name}** is now {LABELS[after]} towards you (was {LABELS[before]}){why}."


def strain_attitude(state: Any, npc_id: str) -> str:
    """The price of a narrow success in a conversation: one step down. Returns the note."""
    states = dict(state.entity_states or {})
    before = attitude_of(states, npc_id)
    if before is None or before == LOWEST:
        return ""
    write_attitude(states, npc_id, value=before - 1)
    state.entity_states = states
    name = str((attitude_entry(states, npc_id) or {}).get("name") or npc_id)
    return change_note(name, before, before - 1)


def mark_attitudes(entities: list[dict[str, Any]], entity_states: Any) -> None:
    """Adds ``attitude`` (value and label) to the NPC cards the client renders, in place."""
    for entity in entities:
        value = attitude_of(entity_states, entity.get("id"))
        if value is not None:
            entity["attitude"] = {"value": value, "label": LABELS[value]}
