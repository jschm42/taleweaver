"""Continues a turn that broke off, when the player sends the same message again."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from typing import Any

from backend.engine.turn.arrival_narration_flow import user_safe_error
from backend.engine.turn.open_turn import APPLYING, NARRATING, restore_turn


async def resume_turn(
    manager: Any, marker: dict[str, Any], language: str | None
) -> AsyncGenerator[str]:
    """Runs what is left of the turn: all of it, or only the narration of the saved outcome."""
    restore_turn(manager, marker)
    phase = marker.get("phase")
    try:
        async for chunk in manager._run_llm_cycle(
            marker["prompt"],
            False,
            language=language,
            narration_only=bool(marker.get("narration_only")) or phase == APPLYING,
            resumed=marker if phase == NARRATING else None,
        ):
            yield chunk
    except Exception as exc:
        error = {"detail": user_safe_error(exc), "retryable": True}
        yield f"event: error\ndata: {json.dumps(error)}\n\n"
    finally:
        manager.arrival_narration = False
        manager.clock_settled = False
