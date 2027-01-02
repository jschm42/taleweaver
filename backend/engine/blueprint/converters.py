"""Converters that turn raw blueprint values into manifest field values.

Every converter raises ``ValueError`` with a user-facing message on bad input.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from backend.engine.interaction.switch_states import (
    STATE_ID_MAX,
    STATE_LABEL_MAX,
    is_valid_state_id,
)
from backend.engine.rules.game_clock import to_minutes

_TRUE_WORDS = {"yes", "true", "on", "1", "y"}
_FALSE_WORDS = {"no", "false", "off", "0", "n"}
STAT_ALIASES = {
    "str": "strength",
    "strength": "strength",
    "dex": "dexterity",
    "dexterity": "dexterity",
    "int": "intelligence",
    "intelligence": "intelligence",
    "wis": "wisdom",
    "wisdom": "wisdom",
    "cha": "charisma",
    "charisma": "charisma",
    "ac": "armor_class",
    "armor_class": "armor_class",
}


def normalize_id(raw: str) -> str:
    """Turn ``@Old Man`` / ``old-man`` / ``##OLD_MAN##`` into ``OLD_MAN``."""
    clean = raw.replace("##", "").strip().strip("\"'").lstrip("@")
    clean = re.sub(r"[^A-Za-z0-9]+", "_", clean).strip("_")
    return clean.upper()


def text(raw: str) -> str:
    return raw.strip()


def integer(raw: str) -> int:
    try:
        return int(raw.strip().lstrip("+"))
    except ValueError as exc:
        raise ValueError(f"expected a whole number, got '{raw.strip()}'") from exc


def percent(raw: str) -> int:
    """A share in percent (1-100); accepts "25" and "25%"."""
    value = integer(raw.strip().rstrip("%"))
    if not 1 <= value <= 100:
        raise ValueError(f"expected a percentage from 1 to 100, got '{raw.strip()}'")
    return value


def boolean(raw: str) -> bool:
    word = raw.strip().lower()
    if word in _TRUE_WORDS:
        return True
    if word in _FALSE_WORDS:
        return False
    raise ValueError(f"expected yes/no, got '{raw.strip()}'")


def ident(raw: str) -> str:
    return normalize_id(raw)


def chapter_ref(raw: str) -> str:
    """A chapter reference: ``2``, ``SEQ_2`` or ``Sequence 2`` -> ``SEQ_2`` (blueprint chapters
    are numbered); any other id is kept as written."""
    match = re.fullmatch(r"\s*(?:(?:seq|sequence|chapter)[\s_-]*)?(\d+)\s*", raw, re.IGNORECASE)
    return f"SEQ_{int(match.group(1))}" if match else normalize_id(raw)


def time_amount(raw: str) -> str:
    """``2h 30m`` / ``1d`` / ``1:30`` / ``90`` -> elapsed minutes as text (kept when unparsable)."""
    minutes = to_minutes(raw)
    return str(minutes) if minutes is not None else raw.strip()


def ident_list(raw: str) -> list[str]:
    return [normalize_id(part) for part in re.split(r"[,+]", raw) if normalize_id(part)]


def switch_states(raw: str) -> dict[str, Any]:
    """``OFF=Dark, HALF-OPEN, ON=Lights on`` -> state IDs plus labels (only when given)."""
    states: list[str] = []
    labels: dict[str, str] = {}
    for part in text_list(raw):
        state_raw, _, label = part.partition("=")
        state = state_raw.strip().upper().replace(" ", "_")
        if not is_valid_state_id(state):
            raise ValueError(
                f"state ID '{state_raw.strip()}' must be 1-{STATE_ID_MAX} characters "
                "(letters, digits, '_' or '-')"
            )
        if len(label.strip()) > STATE_LABEL_MAX:
            raise ValueError(
                f"label of state '{state}' is longer than {STATE_LABEL_MAX} characters"
            )
        states.append(state)
        if label.strip():
            labels[state] = label.strip()
    result: dict[str, Any] = {"switch_states": states}
    if labels:
        result["switch_state_labels"] = labels
    return result


def text_list(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(",") if part.strip()]


def choice(*allowed: str, aliases: dict[str, str] | None = None) -> Callable[[str], str]:
    lookup = {value.lower(): value for value in allowed}
    lookup.update({key.lower(): value for key, value in (aliases or {}).items()})

    def convert(raw: str) -> str:
        key = raw.strip().lower().replace(" ", "_")
        if key not in lookup:
            raise ValueError(f"expected one of {', '.join(allowed)}, got '{raw.strip()}'")
        return lookup[key]

    return convert


def stat_bonus(raw: str) -> dict[str, int]:
    """``str+2, ac-1`` -> ``{"stat_modifier_strength": 2, "stat_modifier_armor_class": -1}``."""
    result: dict[str, int] = {}
    for part in text_list(raw):
        match = re.fullmatch(r"([a-z_]+)\s*([+-]\s*\d+)", part.lower())
        if not match or match.group(1) not in STAT_ALIASES:
            raise ValueError(f"expected bonuses like 'str+2, ac+1', got '{part}'")
        stat = STAT_ALIASES[match.group(1)]
        result[f"stat_modifier_{stat}"] = int(match.group(2).replace(" ", ""))
    return result


def _resource_cost(raw: str) -> tuple[str, int]:
    match = re.fullmatch(r"(mana|stamina)\s+(\d+)", raw.strip().lower())
    if not match:
        raise ValueError(f"expected a cost like 'mana 10' or 'stamina 3', got '{raw.strip()}'")
    return match.group(1), int(match.group(2))


def weapon_cost(raw: str) -> dict[str, Any]:
    kind, amount = _resource_cost(raw)
    return {"weapon_cost_type": kind, "weapon_cost_value": amount}


_EFFECT_RX = re.compile(r"(target|self)\s+([a-z_]+)\s+([+-]?\s*\d+(?:d\d+(?:[+-]\d+)?)?)")
_EFFECT_STATS = {"hp", "mana", "stamina", "mp", "sta"}
_EFFECT_STAT_ALIASES = {"mp": "mana", "sta": "stamina"}


def _effect_stat(raw: str) -> str:
    key = raw.strip().lower()
    stat = _EFFECT_STAT_ALIASES.get(key) or STAT_ALIASES.get(key) or key
    if stat not in {*_EFFECT_STATS, *STAT_ALIASES.values()}:
        raise ValueError(f"unknown stat '{raw.strip()}'")
    return stat


def weapon_effects(raw: str) -> list[dict[str, str]]:
    """``target stamina -1d4, self hp +2`` -> weapon on-hit effects."""
    effects = []
    for part in (p.strip() for p in raw.split(",")):
        match = _EFFECT_RX.fullmatch(part.lower())
        if not match:
            raise ValueError(
                f"expected effects like 'target stamina -1d4, self hp +2', got '{part}'"
            )
        target, stat, amount = match.groups()
        effects.append(
            {"target": target, "stat": _effect_stat(stat), "amount": amount.replace(" ", "")}
        )
    return effects


_ATTACK_CATEGORIES = ("MELEE", "RANGED", "MAGIC")
_ATTACK_DICE_RX = re.compile(r"\d+d\d+(?:[+-]\d+)?")
_ROLL_STAT_NAMES = ("strength", "dexterity", "intelligence", "wisdom", "charisma")


def _attack_option(attack: dict[str, Any], part: str) -> None:
    """One ``|`` part of a main attack: dice, category, stat or ``key: value``."""
    key, sep, value = (p.strip() for p in part.partition(":"))
    word = part.strip().lower().replace(" ", "")
    if not sep and _ATTACK_DICE_RX.fullmatch(word):
        attack["damage_dice"] = word
    elif not sep and word.upper() in _ATTACK_CATEGORIES:
        attack["category"] = word.upper()
    elif not sep and STAT_ALIASES.get(word) in _ROLL_STAT_NAMES:
        attack["hit_stat"] = STAT_ALIASES[word]
    elif sep and key.lower() == "cost":
        attack["cost_type"], attack["cost"] = _resource_cost(value)
    elif sep and key.lower() in ("effects", "hit_effects"):
        attack["effects"] = weapon_effects(value)
    else:
        raise ValueError(
            f"unknown main attack part '{part.strip()}' (use dice like 1d8, melee/ranged/magic, "
            "a stat like str, 'cost: stamina 5' or 'effects: target stamina -1d4')"
        )


def main_attack(raw: str) -> dict[str, Any]:
    """``Longsword | 1d8+1 | melee | str | cost: stamina 5 | effects: target hp -1``."""
    name, *parts = [part.strip() for part in raw.split("|")]
    if not name:
        raise ValueError("expected an attack name first, e.g. 'Longsword | 1d8 | melee | str'")
    attack: dict[str, Any] = {"name": name, "damage_dice": "1d6"}
    for part in parts:
        if part:
            _attack_option(attack, part)
    return attack


def ability_cost(raw: str) -> dict[str, Any]:
    kind, amount = _resource_cost(raw)
    return {"cost_type": kind, "cost": amount}


def ability_damage(raw: str) -> dict[str, Any]:
    value = raw.strip()
    return {"damage_value": value, "damage_type": "ROLLED" if "d" in value.lower() else "FIXED"}


_AREA_SCOPES = {"single": "SINGLE", "splash": "SPLASH", "all": "ALL_ENEMIES"}
MAX_SPLASH_RADIUS = 2


def ability_area(raw: str) -> dict[str, Any]:
    """``single`` / ``splash`` / ``splash 2`` / ``all`` -> target_scope (+ splash_radius)."""
    parts = raw.strip().lower().split()
    scope = _AREA_SCOPES.get(parts[0]) if parts else None
    if not scope or len(parts) > 2:
        raise ValueError(f"expected single, splash [1-2] or all, got '{raw.strip()}'")
    result: dict[str, Any] = {"target_scope": scope}
    if len(parts) == 1:
        return result
    radius = integer(parts[1])
    if scope != "SPLASH" or not 1 <= radius <= MAX_SPLASH_RADIUS:
        raise ValueError(
            f"only splash takes a radius of 1-{MAX_SPLASH_RADIUS}, got '{raw.strip()}'"
        )
    result["splash_radius"] = radius
    return result


def movement(raw: str) -> dict[str, Any]:
    moves = boolean(raw)
    return {"moveable": moves, "movement_type": "MOVABLE" if moves else "STATIONARY"}


def one_way(raw: str) -> bool:
    return not boolean(raw)


_GATE_KEYS = {
    "item": "item",
    "code": "code",
    "rule": "rule",
    "guard": "expression",
}
_MESSAGE_KEYS = {"fail": "fail_message", "success": "success_message"}
_TRANSITION_SCRIPT_KEYS = {
    "script": "on_success_script",
    "on_success": "on_success_script",
    "on_fail": "on_failure_script",
    "on_failure": "on_failure_script",
}


def switch_transition(raw: str) -> dict[str, Any]:
    """``OFF -> ON | item: FUSE | guard: tw.flags.get('X') | fail: It sparks.``"""
    head, *options = [part.strip() for part in raw.split("|")]
    match = re.fullmatch(r"([^->]*)->\s*(.+)", head)
    if not match:
        raise ValueError(f"expected 'FROM -> TO', got '{head}'")
    from_state = match.group(1).strip().upper()
    transition: dict[str, Any] = {
        "from": "" if from_state in ("", "*", "ANY") else from_state,
        "to": match.group(2).strip().upper(),
        "fail_message": "",
    }
    gates: dict[str, str] = {}
    for option in options:
        key, _, value = option.partition(":")
        key = key.strip().lower()
        if key in _GATE_KEYS:
            gates[_GATE_KEYS[key]] = normalize_id(value) if key == "item" else value.strip()
        elif key in _MESSAGE_KEYS:
            transition[_MESSAGE_KEYS[key]] = value.strip()
        elif key in _TRANSITION_SCRIPT_KEYS:
            transition[_TRANSITION_SCRIPT_KEYS[key]] = value.strip()
        else:
            raise ValueError(f"unknown transition option '{key}'")
    if gates:
        transition["gates"] = {"item": "", "code": "", "rule": "", "expression": "", **gates}
    return transition


_EFFECT_TYPES = {
    "flag": "story_flag",
    "unlock_container": "unlock_container",
    "unlock_item": "unlock_item",
    "lock_item": "lock_item",
}


def switch_outcome(raw: str) -> dict[str, Any]:
    """``ON -> flag: POWER_ON; unlock_container: FUSE_BOX; unlock_item: SODA_CAN``."""
    state, arrow, rest = raw.partition("->")
    if not arrow or not state.strip():
        raise ValueError(f"expected 'STATE -> flag: KEY', got '{raw.strip()}'")
    effects: list[dict[str, str]] = []
    for part in [p.strip() for p in rest.split(";") if p.strip()]:
        key, _, value = part.partition(":")
        effect_type = _EFFECT_TYPES.get(key.strip().lower())
        if not effect_type:
            raise ValueError(
                f"unknown outcome effect '{key.strip()}' (use flag, unlock_container, "
                "unlock_item, or lock_item; unlock exits with a script calling tw.exits.unlock)"
            )
        slot = "key" if effect_type == "story_flag" else "target_id"
        effects.append({"type": effect_type, "target_id": "", "key": "", slot: value.strip()})
    return {"on_state": state.strip().upper(), "effects": effects}


_DYNAMIC_ENTITY_TYPES = ("hostile_npc", "friendly_npc", "scenery", "container", "consumable")


def dynamic_zone_id(raw: str) -> str:
    """Normalize a dynamic zone ID to lower_snake_case."""
    cleaned = normalize_id(raw).lower()
    if not cleaned:
        raise ValueError(f"expected a zone ID, got '{raw.strip()}'")
    return cleaned


def dynamic_max_depth(raw: str) -> int:
    """Parse max_depth for a dynamic zone (1..10)."""
    val = integer(raw)
    if not 1 <= val <= 10:
        raise ValueError(f"expected a max_depth between 1 and 10, got '{raw.strip()}'")
    return val


def dynamic_entity_depth(raw: str) -> int | str:
    """Depth of a dynamic zone room an author-placed entity appears in: 1..10 or ``max``."""
    token = raw.strip().lower()
    if token in {"max", "final", "climax", "last"}:
        return "max"
    val = integer(raw)
    if not 1 <= val <= 10:
        raise ValueError(f"expected a depth between 1 and 10 or 'max', got '{raw.strip()}'")
    return val


def dynamic_max_npcs(raw: str) -> int:
    """Parse max_npcs for dynamic scenes (0..5)."""
    val = integer(raw)
    if not 0 <= val <= 5:
        raise ValueError(f"expected max_npcs between 0 and 5, got '{raw.strip()}'")
    return val


_INSTRUCTION_SCOPE_ALIASES: dict[str, str] = {
    "once": "once",
    "first": "first_scene",
    "first_scene": "first_scene",
    "root": "first_scene",
    "max_depth": "max_depth",
    "climax": "max_depth",
    "final": "max_depth",
    "end": "max_depth",
    "all": "all_scenes",
    "all_scenes": "all_scenes",
    "every_scene": "all_scenes",
}


def dynamic_instructions_scope(raw: str) -> str:
    """Normalize dynamic instructions scope (once, first_scene, max_depth, all_scenes)."""
    cleaned = re.sub(r"[\s\-]+", "_", str(raw or "").strip().lower())
    resolved = _INSTRUCTION_SCOPE_ALIASES.get(cleaned)
    if resolved is None:
        raise ValueError(
            f"expected once, first_scene, max_depth, or all_scenes, got '{str(raw or '').strip()}'"
        )
    return resolved


def dynamic_entity_types(raw: str) -> list[str]:
    """Parse comma-separated allowed_entity_types for a dynamic zone."""
    items = [
        re.sub(r"[\s\-]+", "_", part.strip().lower()) for part in raw.split(",") if part.strip()
    ]
    if not items:
        raise ValueError(
            f"expected one or more of {', '.join(_DYNAMIC_ENTITY_TYPES)}, got '{raw.strip()}'"
        )
    allowed = set(_DYNAMIC_ENTITY_TYPES)
    for item in items:
        if item not in allowed:
            raise ValueError(
                f"unknown allowed entity type '{item}' (expected {', '.join(_DYNAMIC_ENTITY_TYPES)})"
            )
    return list(dict.fromkeys(items))


def action_guard(raw: str) -> dict[str, str]:
    """``unequip | tw.switches.get('HANDCUFFS') == 'UNLOCKED' | fail: Locked tight.``."""
    from backend.engine.rules.action_guards import normalize_action_name
    from backend.engine.scripting.sandbox import SafeAstInterpreter

    parts = [part.strip() for part in raw.split("|")]
    if len(parts) < 2 or not parts[0] or not parts[1]:
        raise ValueError(
            "expected 'action | expression [| fail: message]', "
            "e.g. 'unequip | tw.vars.get(\"unlocked\") | fail: Locked!'"
        )
    action = normalize_action_name(parts[0])
    if action is None:
        raise ValueError(
            f"unknown action guard target '{parts[0]}' "
            "(use equip, unequip, use, pickup, drop or transfer)"
        )
    expression = parts[1]
    errors = SafeAstInterpreter.check_expression_syntax(expression)
    if errors:
        raise ValueError(f"invalid guard expression '{expression}': {errors[0]}")
    fail_message = ""
    for opt in parts[2:]:
        if not opt:
            continue
        key, sep, value = opt.partition(":")
        if sep and key.strip().lower() in ("fail", "message", "fail_message"):
            fail_message = value.strip()
            continue
        raise ValueError(f"unknown action guard option '{opt}'")
    return {"action": action, "expression": expression, "fail_message": fail_message}


def _resource_source(text: str) -> dict[str, Any]:
    """``3/5`` and ``5`` are a counter, ``stack ARROWS`` is a stack item."""
    if text.lower().startswith("stack "):
        return {"item_id": text[len("stack ") :].strip().upper()}
    raw_current, sep, raw_max = text.partition("/")
    current = integer(raw_current.strip())
    return {"current": current, "max": integer(raw_max.strip()) if sep else current}


def item_resource(raw: str) -> dict[str, Any]:
    """``Charges: 3/5 | cost: 1 | empty: Out of charges.`` -> normalized resource dict.

    ``stack ARROWS`` (also ``Quiver: stack ARROWS``) uses up the stack item instead of a counter.
    """
    from backend.engine.rules.item_resources import normalize_item_resource

    parts = [part.strip() for part in str(raw or "").split("|")]
    head = parts[0] if parts else ""
    if not head:
        raise ValueError("resource requires a value such as '5' or 'Fuel: 3/5'")
    label = ""
    amount_part = head
    if ":" in head:
        raw_label, _, amount_part = head.partition(":")
        label = raw_label.strip()
    amount_part = amount_part.strip()
    cost_per_use = 1
    empty_message = ""
    for opt in parts[1:]:
        if not opt:
            continue
        key, sep, value = opt.partition(":")
        if not sep:
            raise ValueError(f"unknown resource option '{opt}'")
        k = key.strip().lower()
        if k in ("cost", "cost_per_use"):
            cost_per_use = integer(value.strip())
        elif k in ("empty", "empty_message", "fail"):
            empty_message = value.strip()
        else:
            raise ValueError(f"unknown resource option '{opt}'")
    normalized = normalize_item_resource(
        {
            "label": label,
            **_resource_source(amount_part),
            "cost_per_use": cost_per_use,
            "empty_message": empty_message,
        }
    )
    if normalized is None:
        raise ValueError("resource max must be at least 1")
    return normalized


def _stack_place(raw: str) -> dict[str, Any]:
    """``CELLAR 7`` or ``CELLAR 7 hidden``."""
    words = raw.split()
    hidden = len(words) > 1 and words[-1].lower() == "hidden"
    words = words[:-1] if hidden else words
    if not 1 <= len(words) <= 2:
        raise ValueError(f"stack place '{raw}' must look like 'CELLAR 7' or 'CELLAR 7 hidden'")
    quantity = integer(words[1]) if len(words) == 2 else 1
    return {"at": ident(words[0]), "quantity": quantity, "hidden": hidden}


def item_stack(raw: str) -> dict[str, Any]:
    """``5 | max: 99 | at: CELLAR 7 | at: CHEST 20 hidden`` -> normalized stack dict."""
    from backend.engine.rules.item_stacks import normalize_item_stack

    head, *options = (part.strip() for part in str(raw or "").split("|"))
    stack: dict[str, Any] = {"quantity": integer(head), "max": 0, "places": []}
    for option in filter(None, options):
        key, _, value = (part.strip() for part in option.partition(":"))
        if key.lower() == "max":
            stack["max"] = integer(value)
        elif key.lower() == "at":
            stack["places"].append(_stack_place(value))
        else:
            raise ValueError(f"unknown stack option '{option}'")
    if stack["quantity"] < 1:
        raise ValueError("stack quantity must be at least 1")
    return normalize_item_stack(stack) or stack
