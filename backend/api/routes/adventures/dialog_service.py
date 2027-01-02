"""Resolves the player's answer to a script-opened choice dialog (``tw.dialog.choose``).

The pending dialog lives in ``entity_states``. Resolving it records the choice in the chat
(so the GM keeps continuity), runs the ``on_choice`` handler from the global init script with
the chosen option index, applies the resulting changeset and, when the dialog asked for it,
lets the small model narrate the outcome. The handler may open a follow-up dialog.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from backend.api.routes.adventures.dialog_tree_service import DialogTreeStep
from backend.core.content_rules import adventure_content_rules
from backend.core.llm_router import GameMasterLLM
from backend.engine.characters.hero_profile import protagonist_persona
from backend.engine.checks.core import CheckOutcome
from backend.engine.checks.dialog_checks import DialogChecks
from backend.engine.checks.gating import pay_narrow_price
from backend.engine.checks.messages import check_direction, check_message
from backend.engine.rules.rule_engine import GameOverError
from backend.engine.scripting.dialog import (
    clear_pending_dialog,
    find_option,
    pending_dialog,
)
from backend.engine.scripting.dialog_line import choice_text, dialog_line
from backend.engine.scripting.dialog_tree import is_tree
from backend.engine.scripting.gm_directions import pending_gm_directions, take_gm_directions
from backend.engine.scripting.runner import SCRIPT_ERROR_PREFIX
from backend.engine.turn.after_narration import run_after_narration
from backend.engine.turn.history_compression_window import CHOICE_MESSAGE_PREFIX
from backend.engine.turn.out_of_turn_progress import apply_out_of_turn_progress
from backend.engine.turn.post_turn_hooks import PostTurnHooks
from backend.engine.turn.respawn_flow import end_or_respawn
from backend.engine.turn.story_continuation import continuation_due
from backend.engine.turn.turn_manager import GameTurnManager
from backend.engine.turn.turn_transaction import release_turn_lock, reload_after_wait
from backend.models.chat import ChatMessage
from backend.models.world_entity import WorldEntity

logger = logging.getLogger(__name__)

_NARRATION_HISTORY_LIMIT = 6
_NARRATION_SYSTEM_PROMPT = (
    "You are the Game Master of a text adventure. The player just answered a choice dialog. "
    "Narrate the immediate outcome in 2-4 vivid sentences, in second person. The listed outcome "
    "facts were decided by the game engine and are binding: stay consistent with them and never "
    "invent additional state changes, items, damage or rewards. 'npcs_present' describes the "
    "current personality and goal of the NPCs in the scene: let them shape how those NPCs react. "
    "'protagonist' describes the personality and goal of the player's character: let them color the "
    "tone, gestures and reactions, but never add decisions the player did not make. "
    "'already_shown' holds the narration and dialogue lines the player has just read on screen: "
    "never repeat, quote or paraphrase them; continue the scene right where they end. "
    "'check_result' (if any) says how the answer worked out: stick to it. "
    "Work any 'author_directions' naturally into the narration; a direction that makes an NPC "
    "speak becomes its own dialogue line, in addition to the 2-4 sentences. "
    "Dialogue format (mandatory): every spoken line starts on a NEW line as "
    'Character Name: "Dialogue" (or Character Name: [tag] "Dialogue" with an emotion tag), '
    "separated from the prose by a blank line; NEVER embed quotation marks or spoken dialogue inside prose sentences. "
    "Use colons only for this speaker attribution. No JSON, lists or headings."
)


def _is_story_line(message: Any) -> bool:
    """Narration and NPC speech of the handler (tw.story.narrate, tw.npcs.say), not notices."""
    return getattr(message, "role", "system") == "assistant"


class DialogChoiceResolver:
    """Applies one dialog choice for a session."""

    def __init__(self, manager: GameTurnManager):
        self.manager = manager
        self._check_note = ""
        self._check_direction = ""

    @classmethod
    async def create(cls, db: Any, game_id: str, user: Any) -> DialogChoiceResolver:
        manager = GameTurnManager(db, game_id, user)
        if not await manager.initialize():
            raise HTTPException(status_code=404, detail="Session not found.")
        return cls(manager)

    async def resolve(self, dialog_id: str, index: int, language: Optional[str]) -> dict[str, Any]:
        state = self.manager.state
        if state.session and state.session.status in {"completed", "game_over"}:
            raise HTTPException(status_code=409, detail="The adventure has already ended.")
        dialog = pending_dialog(state.entity_states)
        if dialog is None or dialog.get("id") != dialog_id:
            raise HTTPException(status_code=409, detail="This choice is no longer available.")
        option = find_option(dialog, index)
        if option is None:
            raise HTTPException(status_code=400, detail="Unknown choice.")
        checks = DialogChecks(self.manager.adventure, state, self.manager.avatar)
        if index in checks.locked(dialog):
            raise HTTPException(
                status_code=409, detail="You already tried that, and nothing has changed since."
            )

        self._clear_dialog()
        tree_step = DialogTreeStep(self.manager) if is_tree(dialog) else None
        npc_line = await self._save_speaker_line(dialog)
        answer = choice_text(dialog, option["label"])
        await self.manager._save_chat_message("user", f"{CHOICE_MESSAGE_PREFIX} {answer}")
        outcome = checks.roll(dialog, option) if option.get("check") else None
        rolled = outcome.as_dict() if outcome else None
        check_notes = await self._announce_check(checks, dialog, option, outcome) if outcome else []
        if tree_step:
            messages, ended = await tree_step.run(dialog, option, rolled)
        else:
            messages, ended = await self._run_handler(dialog, option, rolled)
        messages = [*check_notes, *messages]
        if not ended:
            ended = await self._apply_follow_ups(messages)
        if ended:
            messages.extend(await self._announce_ending())
        elif dialog.get("narrate"):
            narration = await self._narrate(dialog, option, messages, language)
            if narration:
                # The directions were handed to this narration; on failure they wait for the next.
                take_gm_directions(self.manager.state)
                await self.manager._save_chat_message("assistant", narration)
                messages.append(narration)
                ended = await self._run_after_narration(messages)
        await self.manager.db.commit()
        # A callback still waits for a narration: the client continues the scene on its own.
        follow_up = not ended and continuation_due(self.manager.state.entity_states)
        shown = [npc_line, *messages] if npc_line else messages
        return {
            "status": "ok",
            "messages": [str(m) for m in shown],
            "continue_story": follow_up,
            "check": rolled,
        }

    async def _announce_check(
        self,
        checks: DialogChecks,
        dialog: dict[str, Any],
        option: dict[str, Any],
        outcome: CheckOutcome,
    ) -> list[str]:
        """Shows the roll and takes the price of a narrow success."""
        self._check_note = check_message(outcome)
        self._check_direction = check_direction(outcome.reason, outcome.grade)
        notes = [self._check_note]
        if option["check"].get("partial_cost", True):
            strained = checks.strain(dialog, option, outcome)
            notes.extend([strained] if strained else pay_narrow_price(self.manager.avatar, outcome))
        for note in notes:
            await self.manager._save_chat_message("system", note)
        return notes

    async def _save_speaker_line(self, dialog: dict[str, Any]) -> str:
        """Writes what the speaker said to the chat, so the story feed reads as a conversation."""
        line = dialog_line(dialog)
        if line is None and is_tree(dialog):
            line = str(dialog.get("prompt") or "").strip()
        if not line:
            return ""
        await self.manager._save_chat_message("assistant", line)
        return line

    async def _run_after_narration(self, messages: list[Any]) -> bool:
        """Callbacks of the narrated directions; returns True when the adventure ended."""
        after_messages, ended = await run_after_narration(self.manager)
        messages.extend(after_messages)
        if ended:
            messages.extend(await self._announce_ending())
        return ended

    async def _apply_follow_ups(self, messages: list[Any]) -> bool:
        """What a turn would do after state changes; returns True when the adventure ended."""
        messages.extend(await PostTurnHooks(self.manager).run_checks())
        progress, terminal_status = await apply_out_of_turn_progress(self.manager)
        messages.extend(progress)
        return terminal_status is not None

    async def _announce_ending(self) -> list[str]:
        """Tells the outcome in the story; the end screen and final report follow on the client."""
        session = self.manager.state.session
        note = str(getattr(session, "status_note", "") or "").strip()
        if not note:
            return []
        await self.manager._save_chat_message("assistant", note)
        return [note]

    def _clear_dialog(self) -> None:
        state = self.manager.state
        entity_states = dict(state.entity_states or {})
        clear_pending_dialog(entity_states)
        state.entity_states = entity_states
        flag_modified(state, "entity_states")

    async def _run_handler(
        self,
        dialog: dict[str, Any],
        option: dict[str, Any],
        check: dict[str, Any] | None = None,
    ) -> tuple[list[Any], bool]:
        """Runs the on_choice handler; returns (messages, adventure_ended)."""
        handler = str(dialog.get("handler") or "")
        runner = self.manager._get_script_runner()
        definitions: dict[str, Any] = {}
        runner.load_init_definitions(definitions)
        if not callable(definitions.get(handler)):
            logger.warning("[Dialog] Handler '%s' is not defined in the init script.", handler)
            # Shown even without debug mode: otherwise the choice silently does nothing.
            note = (
                f"{SCRIPT_ERROR_PREFIX} in 'dialog_{handler}': the choice handler '{handler}' "
                "is not defined in the adventure's init_script, so this choice has no effect."
            )
            await self.manager._save_chat_message("system", note)
            return [note], False

        context = await self.manager._build_script_context()
        choice = {
            "index": option["index"],
            "label": option["label"],
            "dialog_id": dialog["id"],
            "check": check,
        }
        scope = {
            "tw": context,
            "game": context,
            "dialog_choice": choice,
            "player_message": str(option.get("label") or ""),
        }
        runner.execute_code(
            f"{handler}(dialog_choice['index'])", scope, script_id=f"dialog_{handler}"
        )
        try:
            return await self.manager._apply_script_changeset(context.changeset), False
        except GameOverError as goe:
            return [], await end_or_respawn(self.manager, goe)

    async def _narrate(
        self,
        dialog: dict[str, Any],
        option: dict[str, Any],
        outcome: list[Any],
        language: Optional[str],
    ) -> str:
        user = self.manager.user
        settings = user.llm_settings or {}
        provider = (
            settings.get("small_model_provider")
            or settings.get("complex_model_provider")
            or settings.get("preferred_provider")
            or "openai"
        )
        model = settings.get("small_model") or "gpt-4o-mini"
        visible = [m for m in outcome if not str(m).startswith("[DEBUG") and m != self._check_note]
        system_prompt = _NARRATION_SYSTEM_PROMPT + adventure_content_rules(self.manager.adventure)
        if language:
            system_prompt += f" Respond only in {language}."
        payload = {
            "recent_story": await self._recent_history(),
            "speaker": dialog.get("speaker"),
            "question": dialog.get("prompt"),
            "player_choice": option["label"],
            "check_result": self._check_direction,
            "already_shown": [str(m) for m in visible if _is_story_line(m)],
            "outcome_facts": [str(m) for m in visible if not _is_story_line(m)],
            "protagonist": protagonist_persona(self.manager.avatar),
            "npcs_present": await self._scene_npc_personas(),
            "author_directions": pending_gm_directions(self.manager.state.entity_states),
        }
        try:
            llm = GameMasterLLM(user, provider=provider, model_category="small")
            # The choice is applied: save it, so the narration does not block other writes.
            await release_turn_lock(self.manager)
            text = await llm.aexecute_simple_task(
                system_prompt,
                json.dumps(payload, ensure_ascii=False),
                model,
                adventure_id=self.manager.state.template_id,
                game_id=self.manager.state.session_id,
                operation="dialog_choice_narration",
                phase="narration",
            )
        except Exception:
            logger.exception("[Dialog] Narration failed for session %s", self.manager.game_id)
            return ""
        await reload_after_wait(self.manager)
        return str(text or "").strip()

    async def _scene_npc_personas(self) -> list[dict[str, str]]:
        """Visible NPCs in the player's scene with their (possibly script-changed) persona."""
        state = self.manager.state
        res = await self.manager.db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == state.session_id,
                WorldEntity.entity_type == "NPC",
                WorldEntity.current_scene_id == state.current_scene_id,
                WorldEntity.is_hidden.is_(False),
            )
        )
        return [
            {"name": npc.name, "character": npc.character or "", "goal": npc.goal or ""}
            for npc in res.scalars().all()
            if npc.character or npc.goal
        ]

    async def _recent_history(self) -> list[dict[str, str]]:
        res = await self.manager.db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == self.manager.state.session_id)
            .order_by(ChatMessage.created_at.desc())
            .limit(_NARRATION_HISTORY_LIMIT)
        )
        rows = list(reversed(res.scalars().all()))
        return [{"role": r.role, "content": r.content} for r in rows if r.role != "system"]
