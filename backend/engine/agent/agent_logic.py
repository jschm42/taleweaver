import logging
import os
from typing import Any, Optional

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from backend.core.llm_router import GameMasterLLM
from backend.core.prompts import (
    AGENT_PLAYER_TURN_SYSTEM_PROMPT,
    get_play_agent_personality_prompt,
)
from backend.engine.agent.agent_access import uses_monkey_mode, uses_walkthrough
from backend.engine.agent.agent_actions import (
    format_exits_for_agent,
    load_scene_exits,
)
from backend.engine.agent.agent_dialogue import (
    DEFAULT_DIALOGUE_LEVEL,
    dialogue_prompt,
    normalize_dialogue_level,
)
from backend.engine.agent.agent_instruction import (
    instruction_prompt,
    normalize_instruction,
)
from backend.engine.agent.agent_known_map import (
    format_fast_travel,
    format_known_map,
    load_known_map,
)
from backend.engine.agent.agent_memory import format_memories
from backend.engine.agent.agent_objectives import format_objectives
from backend.engine.agent.agent_party_view import format_abilities_and_party
from backend.engine.agent.agent_persona import format_protagonist_profile
from backend.engine.agent.agent_travel import TRAVEL_KEY
from backend.engine.agent.agent_world_view import (
    format_room_objects,
    load_room_entities,
    opened_container_ids,
)
from backend.engine.attitudes.core import LABELS, attitude_of
from backend.engine.interaction.fast_travel_plan import load_travel_plan
from backend.engine.interaction.item_stack_flow import entry_label
from backend.engine.turn.turn_context_helpers import (
    find_active_sequence,
    resolve_sequence_guidance,
)
from backend.engine.turn.turn_llm_pipeline import TurnLlmContextBuilder
from backend.engine.turn.turn_transaction import release_write_lock
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.utils.path_security import (
    ensure_within_data_dir,
    safe_data_path,
    sanitize_path_component,
)

logger = logging.getLogger(__name__)

# Upper bound of the configurable pause between two auto-mode turns.
MAX_STEP_DELAY_SECONDS = 300


def _resolve_session_issue_log_path(session_id: str) -> str:
    """Return the validated AGENTS.md path for a concrete session id."""
    safe_session_id = sanitize_path_component(session_id)
    if not safe_session_id:
        raise ValueError("Invalid session identifier.")

    session_dir = safe_data_path("adventures", "sessions", safe_session_id)
    if not os.path.isdir(session_dir):
        raise ValueError("Session directory does not exist.")

    return ensure_within_data_dir(os.path.join(session_dir, "AGENTS.md"))


class AgentDecision(BaseModel):
    thoughts: str = Field(
        description=(
            "The character's inner voice: what they notice, want and plan next, in first person "
            "and in character (shown to the player)."
        )
    )
    action: str = Field(
        description="The next action or slash command to execute (e.g. '/inspect shelf', 'go north', '/say Hello')."
    )
    is_stuck_or_bug: bool = Field(
        description="True if an error, bug, or unsolvable puzzle prevents proceeding."
    )
    issue_description: str = Field(
        description="Description of the bug, error, or blocker if is_stuck_or_bug is true. Otherwise empty."
    )
    instruction_done: bool = Field(
        default=False,
        description=(
            "True when this action completes the player's instruction, or when it clearly "
            "cannot be done. False without an instruction."
        ),
    )
    remember: list[str] = Field(
        default_factory=list,
        description=(
            "Optional short notes to save in persistent memory for later turns (codes, clues, "
            "facts, or 'Already read <item>'). Keep empty if nothing new needs remembering."
        ),
    )
    forget: list[str] = Field(
        default_factory=list,
        description="Optional note snippets from YOUR MEMORY / NOTES that are now obsolete and can be removed.",
    )


def _resolve_current_scene(ctx: Any, state: Any) -> Any:
    current_scene = getattr(ctx, "current_scene", None)
    if current_scene or not hasattr(ctx, "all_scenes"):
        return current_scene
    cur_id = getattr(state, "current_scene_id", None)
    if not cur_id:
        return None
    return next((s for s in ctx.all_scenes if s.id == cur_id), None)


def _npc_line(npc: Any, state: Any) -> str:
    """One present character, with the attitude the player sees on its card."""
    attitude = attitude_of(getattr(state, "entity_states", None), getattr(npc, "id", ""))
    mood = f" ({LABELS[attitude]} towards you)" if attitude is not None else ""
    return f"- {npc.name}{mood}: {npc.description or 'Present in the scene.'}"


def _format_npcs_context(entities: list[Any], state: Any) -> str:
    visible_npcs = [
        e
        for e in entities
        if getattr(e, "entity_type", "") == "NPC" and not getattr(e, "is_hidden", False)
    ]
    if not visible_npcs:
        return "PRESENT CHARACTERS (NPCs): None"
    lines = [_npc_line(npc, state) for npc in visible_npcs if getattr(npc, "name", None)]
    return "PRESENT CHARACTERS (NPCs):\n" + "\n".join(lines)


def build_player_perception_context(
    adventure: Any, state: Any, ctx: Any, exits_text: str = ""
) -> str:
    """Builds legitimate, player-facing world context for the PlayAgent.

    Enforces fair play: a normal player only sees:
    - Adventure title and premise
    - Current scene name and public description
    - Visible NPCs present in this scene
    - Visible exits leading out of this scene

    Hidden objects, hidden doors, container unlock codes, and Game Master
    secret notes are strictly excluded to preserve fair player constraints.
    """
    parts: list[str] = []

    title = getattr(adventure, "title", "Adventure") or "Adventure"
    desc = getattr(adventure, "description", "") or ""
    parts.append(f"ADVENTURE: {title}\nPREMISE: {desc}" if desc else f"ADVENTURE: {title}")

    current_scene = _resolve_current_scene(ctx, state)
    if current_scene:
        parts.append(f"CURRENT LOCATION: {current_scene.label or current_scene.id}")
        if getattr(current_scene, "description", None):
            parts.append(f"SCENE DESCRIPTION: {current_scene.description}")

    entities = getattr(ctx, "entities", []) or []
    parts.append(_format_npcs_context(entities, state))

    if exits_text:
        parts.append(exits_text)

    if not entities and not exits_text and not current_scene:
        fallback = getattr(ctx, "mechanics_system_prompt", "")
        if fallback:
            parts.append(f"SCENARIO CONTEXT:\n{fallback}")

    return "\n\n".join(parts)


def _build_agent_objective_and_walkthrough(
    adventure: Any,
    state: Any,
    agent_state: dict[str, Any],
) -> tuple[str, str]:
    monkey_mode = uses_monkey_mode(state, agent_state)
    allow_walkthrough = uses_walkthrough(adventure, state, agent_state)

    if monkey_mode:
        objective = (
            "MONKEY MODE (ROBUSTNESS TEST) IS ACTIVE.\n"
            "Your objective is to stress-test the engine by intentionally trying edge cases and bad inputs.\n"
            "Prefer actions that challenge validation (unknown commands, malformed commands, impossible interactions).\n"
            "Do NOT include harmful or illegal content. Stay safe, but be chaotic."
        )
        return objective, "Monkey mode active."

    if not allow_walkthrough:
        walkthrough_text = (
            "WALKTHROUGH ACCESS: DISABLED\n"
            "You do NOT have access to any walkthrough, solution guides, or sequence spoilers.\n"
            "Play naturally as a real human player: explore your surroundings, inspect objects, talk to characters, "
            "and solve puzzles through observation and logical deduction."
        )
        objective = (
            "Your objective is to play through the adventure autonomously as a regular player without walkthrough assistance.\n"
            "Observe the scene carefully, talk to present NPCs (/say), inspect interesting objects (/inspect), "
            "search the area (/search), read discovered notes/books (/read), take useful visible items (/take), "
            "and try reasonable actions to make progress. Learn from the game master's responses."
        )
        return objective, walkthrough_text

    seq_walkthrough, _ = resolve_sequence_guidance(adventure, state)
    active_seq = find_active_sequence(adventure, state)
    seq_title = ""
    if active_seq:
        seq_title = active_seq.get("title") or active_seq.get("name") or ""

    walkthrough_text = "No specific walkthrough available for this sequence."
    if seq_walkthrough:
        header = (
            f"CURRENT SEQUENCE WALKTHROUGH ({seq_title}):"
            if seq_title
            else "CURRENT SEQUENCE WALKTHROUGH:"
        )
        walkthrough_text = f"{header}\n{seq_walkthrough}"

    objective = (
        "Your objective is to play through the adventure as efficiently and purposefully as possible, "
        "following the current sequence walkthrough step-by-step while remaining in character.\n"
        "Analyze the current room, visible items, NPCs, and dialogue. If the current situation matches "
        "a step in the walkthrough, take that action to advance the story."
    )
    return objective, walkthrough_text


_HISTORY_ROLE_LABELS = {
    "user": "YOU",
    "player": "YOU",
    "assistant": "GAME MASTER",
    "system": "SYSTEM",
}
_HISTORY_MAX_CHARS = 600


def format_agent_history(history: list[dict[str, str]]) -> str:
    """Renders recent chat messages so the agent remembers what it already tried."""
    lines = []
    for msg in history:
        label = _HISTORY_ROLE_LABELS.get(str(msg.get("role") or "").lower())
        content = " ".join(str(msg.get("content") or "").split())
        if not label or not content:
            continue
        if len(content) > _HISTORY_MAX_CHARS:
            content = content[:_HISTORY_MAX_CHARS] + "..."
        line = f"{label}: {content}"
        # Agent actions are stored as both "player" and "user" messages; show them once.
        if lines and lines[-1] == line:
            continue
        lines.append(line)
    return "\n".join(lines) if lines else "(no history yet - the adventure just started)"


class AgentService:
    @staticmethod
    def get_agent_state(state: SessionState) -> dict[str, Any]:
        """Helper to get transient agent state out of entity_states."""
        if not state.entity_states:
            state.entity_states = {}
        if "__agent__" not in state.entity_states:
            state.entity_states["__agent__"] = {
                "active": False,
                "failure_count": 0,
                "monkey_mode": False,
                "allow_walkthrough": True,
                "step_by_step": False,
                "personality": "casual",
                "custom_personality": "",
            }
        agent_state = state.entity_states["__agent__"]
        modified = False
        for key, default in (
            ("monkey_mode", False),
            ("allow_walkthrough", True),
            ("step_by_step", False),
            ("personality", "casual"),
            ("custom_personality", ""),
            ("step_delay", 0),
            ("wait_for_tts", True),
            ("dialogue_level", DEFAULT_DIALOGUE_LEVEL),
        ):
            if key not in agent_state:
                agent_state[key] = default
                modified = True
        # Migrate the legacy German personality key.
        if agent_state.get("personality") in ("buerokrat", "bürokrat"):
            agent_state["personality"] = "bureaucrat"
            modified = True
        if modified:
            state.entity_states["__agent__"] = agent_state
            flag_modified(state, "entity_states")
        return agent_state

    @staticmethod
    def set_agent_active(state: SessionState, active: bool) -> None:
        """Helper to toggle agent state active and reset failures."""
        agent_state = AgentService.get_agent_state(state)
        agent_state["active"] = active
        if active:
            agent_state["failure_count"] = 0
        else:
            # A trip started by the agent does not resume when the player starts it again.
            agent_state.pop(TRAVEL_KEY, None)
        state.entity_states["__agent__"] = agent_state
        flag_modified(state, "entity_states")

    @staticmethod
    def set_personality(
        state: SessionState, personality: str, custom_text: Optional[str] = None
    ) -> None:
        """Set the play-agent personality (casual, bureaucrat, powerplayer, custom)."""
        agent_state = AgentService.get_agent_state(state)
        normalized = (personality or "casual").strip().lower()
        if normalized in ("bürokrat", "buerokrat"):
            normalized = "bureaucrat"
        agent_state["personality"] = normalized
        if custom_text is not None:
            agent_state["custom_personality"] = custom_text
        state.entity_states["__agent__"] = agent_state
        flag_modified(state, "entity_states")

    @staticmethod
    def set_monkey_mode(state: SessionState, enabled: bool) -> None:
        """Enable/disable monkey mode for the autonomous play-agent in this session."""
        agent_state = AgentService.get_agent_state(state)
        agent_state["monkey_mode"] = enabled
        state.entity_states["__agent__"] = agent_state
        flag_modified(state, "entity_states")

    @staticmethod
    def set_walkthrough_allowed(state: SessionState, allowed: bool) -> None:
        """Enable/disable sequence walkthrough access for the play-agent."""
        agent_state = AgentService.get_agent_state(state)
        agent_state["allow_walkthrough"] = allowed
        state.entity_states["__agent__"] = agent_state
        flag_modified(state, "entity_states")

    @staticmethod
    def set_step_by_step(state: SessionState, enabled: bool) -> None:
        """Enable/disable step-by-step confirmation mode for the play-agent."""
        agent_state = AgentService.get_agent_state(state)
        agent_state["step_by_step"] = enabled
        state.entity_states["__agent__"] = agent_state
        flag_modified(state, "entity_states")

    @staticmethod
    def set_step_delay(state: SessionState, seconds: int) -> None:
        """Pause in seconds between two agent turns in auto mode."""
        agent_state = AgentService.get_agent_state(state)
        agent_state["step_delay"] = max(0, min(int(seconds), MAX_STEP_DELAY_SECONDS))
        state.entity_states["__agent__"] = agent_state
        flag_modified(state, "entity_states")

    @staticmethod
    def set_wait_for_tts(state: SessionState, enabled: bool) -> None:
        """In auto mode, start the next turn only after the narration was read aloud."""
        agent_state = AgentService.get_agent_state(state)
        agent_state["wait_for_tts"] = enabled
        # Remembers the player's own choice, so starting the agent again keeps it.
        agent_state["wait_for_tts_chosen"] = True
        state.entity_states["__agent__"] = agent_state
        flag_modified(state, "entity_states")

    @staticmethod
    def set_instruction(state: SessionState, text: str | None) -> str:
        """Stores (or clears with "") the player's instruction; returns the stored text."""
        agent_state = AgentService.get_agent_state(state)
        instruction = normalize_instruction(text)
        agent_state["instruction"] = instruction
        if instruction:
            # The player's instruction replaces a trip the agent was on.
            agent_state.pop(TRAVEL_KEY, None)
        state.entity_states["__agent__"] = agent_state
        flag_modified(state, "entity_states")
        return instruction

    @staticmethod
    def set_dialogue_level(state: SessionState, level: str) -> None:
        """How much the agent talks with characters (see ``agent_dialogue.DIALOGUE_LEVELS``)."""
        agent_state = AgentService.get_agent_state(state)
        agent_state["dialogue_level"] = normalize_dialogue_level(level) or DEFAULT_DIALOGUE_LEVEL
        state.entity_states["__agent__"] = agent_state
        flag_modified(state, "entity_states")

    @staticmethod
    def increment_failure(state: SessionState) -> int:
        """Increment transient failure count. If >= 3, deactivate agent."""
        agent_state = AgentService.get_agent_state(state)
        count = agent_state.get("failure_count", 0) + 1
        agent_state["failure_count"] = count
        if count >= 3:
            agent_state["active"] = False
        state.entity_states["__agent__"] = agent_state
        flag_modified(state, "entity_states")
        return count

    @staticmethod
    def reset_failures(state: SessionState) -> None:
        """Reset consecutive failures to 0."""
        agent_state = AgentService.get_agent_state(state)
        agent_state["failure_count"] = 0
        state.entity_states["__agent__"] = agent_state
        flag_modified(state, "entity_states")

    @staticmethod
    def log_issue(
        session_id: str,
        thoughts: str,
        action: str,
        issue_description: str,
        history_summary: str,
    ) -> None:
        """Append agent issues to the existing AGENTS.md inside the resolved session directory."""
        try:
            file_path = _resolve_session_issue_log_path(session_id)
        except ValueError:
            logger.warning(
                "Agent issue log skipped: invalid or missing session directory for session_id=%s",
                session_id,
            )
            return

        mode = "a" if os.path.exists(file_path) else "w"
        with open(file_path, mode, encoding="utf-8") as f:
            if mode == "w":
                f.write(f"# TaleWeaver Agent Issues Log - Session {session_id}\n\n")
                f.write(
                    "This file contains bugs, unsolvable puzzles, or errors encountered during autonomous gameplay.\n\n"
                )

            f.write("## Issue Detected\n")
            f.write(f"- **Thoughts:** {thoughts}\n")
            f.write(f"- **Attempted Action:** {action}\n")
            f.write(f"- **Issue Description:** {issue_description}\n")
            f.write(f"- **Recent History Summary:** {history_summary}\n")
            f.write("\n---\n\n")

    @staticmethod
    async def get_decision(
        db: AsyncSession,
        game_id: str,
        user: User,
        state: SessionState,
        avatar: Avatar,
        adventure: AdventureTemplate,
        manager: Any,
    ) -> AgentDecision:
        """Runs the simple LLM to determine the agent's next action using legitimate player context."""
        builder = TurnLlmContextBuilder(manager)
        ctx = await builder.build_context(user_msg="", language=None)

        agent_state = AgentService.get_agent_state(state)
        visible_scene_items_text = format_room_objects(
            await load_room_entities(db, state), opened_container_ids(agent_state)
        )
        objective_block, walkthrough_text = _build_agent_objective_and_walkthrough(
            adventure, state, agent_state
        )
        scene_exits = await load_scene_exits(db, game_id, state.current_scene_id, state)
        known_map = format_known_map(await load_known_map(db, game_id, state))
        travel_plan = await load_travel_plan(db, state, adventure)
        fast_travel_block = "" if travel_plan.blocked else format_fast_travel(travel_plan.points)
        if fast_travel_block:
            known_map += "\n\n" + fast_travel_block
        player_world_context = build_player_perception_context(
            adventure, state, ctx, f"{format_exits_for_agent(scene_exits)}\n\n{known_map}"
        )

        inventory_names = [entry_label(i, state.entity_states) for i in (avatar.inventory or [])]

        llm_settings = getattr(user, "llm_settings", None) or {}
        agent_personality = (
            agent_state.get("personality") or llm_settings.get("play_agent_personality") or "casual"
        )
        agent_custom_personality = (
            agent_state.get("custom_personality")
            or llm_settings.get("play_agent_custom_personality")
            or ""
        )
        personality_prompt = get_play_agent_personality_prompt(
            agent_personality, agent_custom_personality
        )

        system_prompt = AGENT_PLAYER_TURN_SYSTEM_PROMPT.format(
            name=avatar.name,
            role=avatar.role or "Adventurer",
            level=getattr(avatar, "level", 1),
            exp=avatar.exp or 0,
            hp=avatar.hp,
            max_hp=avatar.max_hp,
            stamina=avatar.stamina,
            max_stamina=avatar.max_stamina,
            mana=avatar.mana,
            max_mana=avatar.max_mana,
            inventory=", ".join(inventory_names) if inventory_names else "Empty",
            equipment=avatar.equipment or "None",
            protagonist_profile=format_protagonist_profile(avatar),
            personality_prompt=personality_prompt,
            dialogue_prompt=dialogue_prompt(agent_state.get("dialogue_level")),
            mechanics_system_prompt=player_world_context,
            visible_scene_items_text=visible_scene_items_text,
            memories_text=format_memories(agent_state),
            abilities_text=await format_abilities_and_party(db, state, avatar),
            objectives_text=format_objectives(adventure, state),
            walkthrough_text=walkthrough_text,
            instruction_text=instruction_prompt(agent_state),
            objective_block=objective_block,
        )

        user_prompt = (
            "RECENT GAME HISTORY (oldest first):\n"
            f"{format_agent_history(getattr(ctx, 'history', None) or [])}\n\n"
            "Based on this history and your current location, what is the single next action or "
            "command you want to perform? Do not repeat an action that already failed or produced "
            "no progress; try something different instead. If you are truly stuck or encountered "
            "an error/bug, report it."
        )

        llm_settings = user.llm_settings or {}
        provider = llm_settings.get("play_agent_model_provider") or ctx.small_model_provider
        model = llm_settings.get("play_agent_model") or ctx.small_model
        gm_llm = GameMasterLLM(user=user, provider=provider, model_category="play_agent")

        try:
            await release_write_lock(db)
            return await gm_llm.aexecute_complex_task(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_model=AgentDecision,
                model=model,
                adventure_id=adventure.id,
                game_id=game_id,
                operation="agent_turn",
                phase="decision",
            )
        except Exception as e:
            logger.exception("Failed to run agent decision LLM call")
            return AgentDecision(
                thoughts="Failed to contact GM model or parse JSON output.",
                action="Wait a moment.",
                is_stuck_or_bug=True,
                issue_description=f"LLM call exception: {str(e)}",
            )
