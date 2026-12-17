"""Scoped Game Master context: what the GM may know this turn (docs/specs/gm_context.md).

The GM gets the adventure's ``premise`` (setting frame, no twists), the titles of finished
chapters, the active chapter (title, player-facing description, secret ``gm_brief``,
walkthrough, goal), the current region and scene. It never gets the story text
(``original_prompt``, informational only) or the whole ``plot`` (the author's arc); the plot is
only the fallback premise of older adventures that have none.

Quests and awards with a ``sequence_id`` are visible from their chapter on (linear progression)
or only while their chapter is active (dynamic progression). Lock rules and chat-mode world
lists are limited to the current region.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from backend.engine.characters.hero_text import fill_hero, hero_from_state
from backend.engine.turn.turn_context_helpers import find_active_sequence, resolve_sequence_guidance

STORY_SO_FAR_TEXT_CHARS = 200


@dataclass(frozen=True)
class GmStaticContext:
    """The texts of the static GM prompt (both passes)."""

    premise: str
    story_so_far: str
    chapter: str
    rules: str
    walkthrough: str
    completed_condition: str
    gameover_condition: str


def premise_text(adventure: Any, state: Any) -> str:
    """The adventure's premise; older adventures without one fall back to their plot."""
    premise = str(getattr(adventure, "premise", None) or "").strip()
    if premise:
        return premise
    return str(getattr(state, "plot", None) or getattr(adventure, "plot", None) or "").strip()


def _ordered_chapters(adventure: Any) -> list[dict[str, Any]]:
    chapters = [s for s in getattr(adventure, "sequences", None) or [] if isinstance(s, dict)]
    return sorted(chapters, key=lambda seq: seq.get("order", 1))


def _is_linear(adventure: Any) -> bool:
    return str(getattr(adventure, "sequence_progression_mode", None) or "linear") != "dynamic"


def chapter_block(chapter: dict[str, Any] | None, hero: Any) -> str:
    """CURRENT CHAPTER block: title, player-facing description and the secret GM brief."""
    if not chapter:
        return ""
    title = str(chapter.get("title") or chapter.get("id") or "").strip()
    lines = [f"\nCURRENT CHAPTER: {fill_hero(title, hero)}"]
    description = str(chapter.get("description") or "").strip()
    if description:
        lines.append(f"Chapter situation (known to the player): {fill_hero(description, hero)}")
    brief = str(chapter.get("gm_brief") or "").strip()
    if brief:
        lines.append(
            "CHAPTER GM BRIEF (secret; reveal only through play): " + fill_hero(brief, hero)
        )
    return "\n".join(lines) + "\n"


def story_so_far_block(adventure: Any, chapter: dict[str, Any] | None, hero: Any) -> str:
    """STORY SO FAR: the chapters before the active one (linear progression only)."""
    if not chapter or not _is_linear(adventure):
        return ""
    active_order = chapter.get("order", 1)
    lines = []
    for done in _ordered_chapters(adventure):
        if done.get("order", 1) >= active_order or done.get("id") == chapter.get("id"):
            continue
        title = fill_hero(str(done.get("title") or done.get("id") or "").strip(), hero)
        outcome = str(done.get("on_end_sequence_text") or "").strip()[:STORY_SO_FAR_TEXT_CHARS]
        lines.append(f"- {title}: {fill_hero(outcome, hero)}" if outcome else f"- {title}")
    if not lines:
        return ""
    return "\nSTORY SO FAR (finished chapters):\n" + "\n".join(lines) + "\n"


def build_gm_static_context(adventure: Any, state: Any) -> GmStaticContext:
    """Everything the static GM prompt carries, scoped to the active chapter."""
    hero = hero_from_state(getattr(state, "entity_states", None))
    chapter = find_active_sequence(adventure, state)
    walkthrough, end_condition = resolve_sequence_guidance(adventure, state)
    gameover = getattr(state, "gameover_condition", None) or adventure.gameover_condition
    return GmStaticContext(
        premise=fill_hero(premise_text(adventure, state), hero),
        story_so_far=story_so_far_block(adventure, chapter, hero),
        chapter=chapter_block(chapter, hero),
        rules=getattr(state, "rules", None) or adventure.rules or "",
        walkthrough=walkthrough,
        completed_condition=end_condition or "",
        gameover_condition=gameover or "",
    )


# --- Chapter-bound quests and awards ---------------------------------------------------


def _chapter_orders(adventure: Any) -> dict[str, Any]:
    return {str(s.get("id")): s.get("order", 1) for s in _ordered_chapters(adventure)}


def in_chapter_scope(entry: Any, adventure: Any, state: Any) -> bool:
    """Whether a quest or award is visible to the GM in the active chapter.

    Entries without ``sequence_id`` (or naming an unknown chapter) are adventure-wide. Linear
    progression shows a chapter's entries from that chapter on; dynamic progression only while
    that chapter is active.
    """
    seq_id = str((entry or {}).get("sequence_id") or "").strip() if isinstance(entry, dict) else ""
    orders = _chapter_orders(adventure)
    if not seq_id or seq_id not in orders:
        return True
    active = find_active_sequence(adventure, state)
    if not active:
        return False
    if seq_id == str(active.get("id")):
        return True
    return _is_linear(adventure) and orders[seq_id] < active.get("order", 1)


def chapter_scoped(entries: Iterable[Any], adventure: Any, state: Any) -> list[Any]:
    return [e for e in entries if in_chapter_scope(e, adventure, state)]


# --- Region scope ----------------------------------------------------------------------


def region_scene_ids(scenes: Iterable[Any], current_scene_id: Any) -> set[str] | None:
    """Scene ids of the current scene's region; ``None`` (no limit) when the current scene has
    no region (runtime dynamic scenes, sessions from before regions)."""
    scene_list = list(scenes)
    current = str(current_scene_id or "")
    section = next(
        (getattr(s, "section_id", None) for s in scene_list if str(s.id) == current), None
    )
    if not section:
        return None
    return {str(s.id) for s in scene_list if getattr(s, "section_id", None) == section} | {current}


def in_region(scene_id: Any, region: set[str] | None) -> bool:
    return region is None or str(scene_id or "") in region


def region_scenes(scenes: Iterable[Any], current_scene_id: Any, exits: Iterable[Any]) -> list[Any]:
    """Scenes of the current region plus the destinations of the current scene's exits."""
    scene_list = list(scenes)
    region = region_scene_ids(scene_list, current_scene_id)
    if region is None:
        return scene_list
    reachable = region | {str(getattr(ex, "to_scene_id", "") or "") for ex in exits}
    return [s for s in scene_list if str(s.id) in reachable]
