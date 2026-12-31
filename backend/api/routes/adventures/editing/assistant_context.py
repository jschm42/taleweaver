"""Builds what the editor assistant gets to see of the adventure.

``page``: a short overview, the open page with its unsaved input, the elements the author
names, what those refer to, and every place that uses them. ``adventure``: all elements in full instead.
"""

import json
import re
from typing import Any, Optional

from backend.api.routes.adventures.editing.ai_fix_context import (
    _focus_target,
    _format_neighbors,
)
from backend.api.routes.adventures.editing.assistant_references import find_references
from backend.api.routes.adventures.editing.assistant_world import WorldRow, find_row, world_rows
from backend.schemas.assistant import AssistantPage, ContextLevel

_OVERVIEW_TEXT_LIMIT = 600
_MAX_MENTIONED = 4
_MAX_LINKED = 6
_MIN_NAME_LENGTH = 4
_LIST_HEADINGS = (
    ("section", "REGIONS"),
    ("scene", "SCENES"),
    ("npc", "NPCS"),
    ("object", "OBJECTS"),
    ("sequence", "CHAPTERS"),
    ("quest", "QUESTS"),
    ("protagonist", "PLAYABLE CHARACTERS"),
    ("cutscene", "CUT-SCENES"),
)
_MENTIONABLE = frozenset(kind for kind, _heading in _LIST_HEADINGS) | {"exit"}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _clip(value: Any) -> str:
    text = str(value or "").strip()
    return text if len(text) <= _OVERVIEW_TEXT_LIMIT else text[:_OVERVIEW_TEXT_LIMIT] + "..."


def _list_entry(row: WorldRow) -> str:
    place = row.data.get("current_scene_id") or row.data.get("section_id")
    details = [str(d) for d in (row.data.get("item_type"), place and f"in {place}") if d]
    suffix = f" ({', '.join(details)})" if details else ""
    return f"- {row.id}: {row.name}{suffix}"


def _lists_block(rows: list[WorldRow]) -> str:
    blocks: list[str] = []
    for kind, heading in _LIST_HEADINGS:
        entries = [_list_entry(row) for row in rows if row.kind == kind]
        if entries:
            blocks.append(f"{heading} ({len(entries)})\n" + "\n".join(entries))
    return "\n\n".join(blocks)


def _overview(rows: list[WorldRow]) -> str:
    adventure = rows[0].data
    return (
        "=== ADVENTURE OVERVIEW ===\n"
        f"Adventure Title: {adventure.get('title', '')}\n"
        f"Language: {adventure.get('language', '')}\n"
        f"Tone: {adventure.get('tone', 'Neutral')}\n"
        f"Rule Mode: {adventure.get('rule_enforcement_mode', 'rpg')}\n"
        f"Start scene: {adventure.get('start_scene_id', '')}\n"
        f"Teaser: {_clip(adventure.get('teaser'))}\n"
        f"Premise: {_clip(adventure.get('premise'))}\n\n"
        f"{_lists_block(rows)}\n"
    )


def _whole_adventure(rows: list[WorldRow]) -> str:
    kinds = dict.fromkeys(row.kind for row in rows)
    blocks = []
    for kind in kinds:
        lines = "\n".join(_json(row.data) for row in rows if row.kind == kind)
        blocks.append(f"=== {kind.upper()} (all, in full) ===\n{lines}")
    return "\n\n".join(blocks) + "\n"


def unsaved_values(page: AssistantPage, row: Optional[WorldRow]) -> dict[str, Any]:
    """Form values that differ from what is stored; all of them for a new element."""
    saved = row.data if row else {}
    return {
        key: value
        for key, value in page.values.items()
        if value != saved.get(key) and (value or saved.get(key))
    }


def _page_block(page: AssistantPage, row: Optional[WorldRow], in_full: bool) -> str:
    lines = [f"=== OPEN PAGE: {page.page} {page.label} ==="]
    if row is not None:
        lines.append(f"The author is editing {row.kind} {row.id}.")
        if in_full:
            lines.append(f"Stored values, in full: {_json(row.data)}")
    unsaved = unsaved_values(page, row)
    if unsaved:
        lines.append(f"UNSAVED INPUT (newer than the stored values): {_json(unsaved)}")
    return "\n".join(lines) + "\n"


def _is_mentioned(row: WorldRow, message: str) -> bool:
    if re.search(rf"(?<!\w){re.escape(row.id)}(?!\w)", message):
        return len(row.id) >= _MIN_NAME_LENGTH
    if len(row.name) < _MIN_NAME_LENGTH:
        return False
    return re.search(rf"(?<!\w){re.escape(row.name)}(?!\w)", message, re.IGNORECASE) is not None


def mentioned_rows(rows: list[WorldRow], message: str) -> list[WorldRow]:
    """Elements the author names by id or name."""
    found = [r for r in rows if r.kind in _MENTIONABLE and _is_mentioned(r, message)]
    return found[:_MAX_MENTIONED]


def linked_rows(rows: list[WorldRow], targets: list[WorldRow]) -> list[WorldRow]:
    """Elements the targets name by id, such as the key of a chest."""
    texts = [_json(target.data) for target in targets]
    found = [
        row
        for row in rows
        if row.kind in _MENTIONABLE - {"scene", "section"}
        and row not in targets
        and any(re.search(rf"(?<!\w){re.escape(row.id)}(?!\w)", text) for text in texts)
    ]
    return found[:_MAX_LINKED]


def _references_block(rows: list[WorldRow], targets: list[WorldRow]) -> str:
    blocks = []
    for target in targets:
        lines = find_references(rows, target) or ["- (nowhere)"]
        blocks.append(
            f"=== WHERE {target.kind} {target.id} IS USED (complete) ===\n" + "\n".join(lines)
        )
    return "\n\n".join(blocks) + "\n" if blocks else ""


def _neighbors_block(summary: dict[str, Any], row: Optional[WorldRow]) -> str:
    if row is None:
        return ""
    _target, neighbors = _focus_target(summary, row.kind, row.id)
    text = _format_neighbors(neighbors)
    return f"=== NEIGHBOURS (texts ending in ... are shortened) ===\n{text}" if text else ""


def build_context(
    payload: Any,
    summary: dict[str, Any],
    *,
    page: Optional[AssistantPage],
    message: str,
    level: ContextLevel,
) -> str:
    """The context part of the assistant's user prompt."""
    rows = world_rows(payload)
    row = find_row(rows, page.target_type, page.target_id) if page else None
    named = [r for r in mentioned_rows(rows, message) if r is not row]
    targets = [r for r in (row, *named) if r is not None and r.kind != "adventure"]

    blocks: list[str] = []
    if level == "adventure":
        blocks.append(_whole_adventure(rows))
    else:
        blocks.append(_overview(rows))
        shown = [*named, *linked_rows(rows, targets)]
        blocks += [f"=== {r.kind.upper()} {r.id}, in full ===\n{_json(r.data)}\n" for r in shown]
        blocks.append(_neighbors_block(summary, row))
    if page is not None:
        blocks.append(_page_block(page, row, in_full=level == "page"))
    blocks.append(_references_block(rows, targets))
    return "\n".join(block for block in blocks if block)
