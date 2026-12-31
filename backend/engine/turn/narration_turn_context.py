"""Builds the per-turn part of the narration prompt (Pass 2): state, outcome and reminders."""

from __future__ import annotations

from typing import Any

from backend.core.narration_styles import narration_style_reminder
from backend.core.voice_tags import vocal_tag_reminder
from backend.engine.conversations.npc_conversation_flow import conversation_reminder
from backend.engine.scripting.gm_directions import format_gm_directions, take_gm_directions
from backend.engine.turn.check_flow import check_reminder
from backend.engine.turn.dialog_narration import open_choice_reminder
from backend.engine.turn.silent_protagonist import silent_protagonist_reminder
from backend.engine.turn.turn_prompt_layout import (
    build_exit_description_task,
    build_narration_turn_block,
    build_outcome_json,
)


def _reminders(
    manager: Any, extra_reminders: list[str], *, vocal_tags: bool, language: str | None
) -> list[str]:
    # The dialogue format reminder is appended last by build_narration_turn_block.
    reminders: list[str] = [
        narration_style_reminder(getattr(manager.state, "narration_style", None))
    ]
    if vocal_tags:
        reminders.append(vocal_tag_reminder())
    choice_note = open_choice_reminder(manager.state.entity_states)
    if choice_note:
        # A trigger of this turn opened a choice dialog: its answer decides, not Pass 2.
        reminders.append(choice_note)
    beat_note = conversation_reminder(manager.state)
    if beat_note:
        reminders.append(beat_note)
    reminders.extend(extra_reminders)
    silent_note = silent_protagonist_reminder(manager.state, manager.avatar)
    if silent_note:
        reminders.append(silent_note)
    if language:
        reminders.append(
            f"Respond in {language.upper()} only (except voice tags like [curious], which MUST always remain in English). "
            "Never translate proper names (characters, places, items); keep them exactly as written."
        )
    return reminders


async def build_turn_context(
    manager: Any,
    state_block: str,
    game_event: Any,
    rule_violations: list[str],
    *,
    exits_wanted: bool,
    extra_reminders: list[str],
    vocal_tags: bool,
    language: str | None,
) -> str:
    """The TURN RESOLUTION text; uses up the one-time directions stored in the session."""
    if rule_violations and game_event:
        game_event.narrative_description = (
            "The attempted action failed and was reverted due to the following rule violations: "
            + "; ".join(rule_violations)
        )
    draft_narration, outcome_json = build_outcome_json(game_event)

    check_note = check_reminder(game_event)
    if check_note:
        extra_reminders = [check_note, *extra_reminders]

    exits_task = ""
    if exits_wanted:
        exits_task = build_exit_description_task(await manager._build_scene_exits_context_json())

    return build_narration_turn_block(
        state_block,
        draft_narration,
        outcome_json,
        rule_violations,
        exits_task=exits_task,
        reminders=tuple(
            _reminders(manager, extra_reminders, vocal_tags=vocal_tags, language=language)
        ),
        # Script directions (tw.story.direct) are used by this narration only.
        author_directions=format_gm_directions(take_gm_directions(manager.state)),
    )
