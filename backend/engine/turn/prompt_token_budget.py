"""Token budget of the Pass 1 / Pass 2 prompt blocks of one turn.

Splits the prompts the turn pipeline really sends (system prompt, response schema and
the per-turn user message) into named blocks and estimates each block's tokens as
``ceil(chars / 4)``. The prompt parts that ``GameTurnManager`` joins into its system
prompts come from the shared builders below, so the report cannot drift from production.

The module needs no database or manager: callers pass a ``TurnLlmContext`` (from
``TurnLlmContextBuilder.build_context``) plus the adventure, session state and the
per-turn extras. ``scripts/prompt_token_budget.py`` is the CLI; the editor page
"Features & token budget" can reuse ``build_prompt_budget`` as well.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from backend.core import prompts
from backend.core.content_rules import content_rules_block
from backend.core.llm_provider_config import compact_json_schema
from backend.core.narration_styles import narration_style_rules
from backend.core.narrator_voices import narrator_voice_rules
from backend.core.prose_craft import PROSE_CRAFT_RULES
from backend.engine.features.rules import (
    compose_mechanics_suffix,
    compose_narration_formatting,
)
from backend.engine.interaction.llm_intents import MechanicsIntent
from backend.engine.sessions.memory_manager import MemoryManager
from backend.engine.turn.gm_context import build_gm_static_context
from backend.engine.turn.turn_prompt_layout import format_recent_narration

CHARS_PER_TOKEN = 4
PART_SEPARATOR = "\n\n"
STATIC_FRAME_KEY = "static_frame"
STATIC_PROMPT_KEY = "static_prompt"
PREVIEW_CHARS = 80
ESTIMATION_METHOD = (
    "Estimated: ceil(chars / 4) per block; schema/static/state blocks from "
    "TurnLlmContextBuilder.build_context"
)
PASS_NAMES = ("pass1", "pass2")


def estimate_tokens(text: str) -> int:
    """Rough token count of ``text``: one token per four characters, rounded up."""
    if not text:
        return 0
    return math.ceil(len(text) / CHARS_PER_TOKEN)


@dataclass(frozen=True)
class PromptPart:
    """A named piece of prompt text."""

    key: str
    label: str
    text: str


@dataclass(frozen=True)
class PromptBlock:
    """Size of one prompt block of a pass."""

    key: str
    label: str
    pass_name: str
    role: str
    chars: int
    tokens: int
    preview: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "pass": self.pass_name,
            "role": self.role,
            "chars": self.chars,
            "tokens": self.tokens,
            "preview": self.preview,
        }


@dataclass(frozen=True)
class PromptBudgetReport:
    """All measured blocks of one turn, with per-pass totals."""

    blocks: tuple[PromptBlock, ...]
    session_id: str | None = None
    adventure_id: str | None = None
    adventure_title: str | None = None
    rule_enforcement_mode: str | None = None
    user_message: str | None = None
    method: str = ESTIMATION_METHOD
    notes: tuple[str, ...] = field(default_factory=tuple)

    def blocks_for(self, pass_name: str) -> tuple[PromptBlock, ...]:
        return tuple(block for block in self.blocks if block.pass_name == pass_name)

    def pass_totals(self) -> dict[str, int]:
        """Tokens per pass and overall (sum of the listed blocks)."""
        totals = {name: sum(b.tokens for b in self.blocks_for(name)) for name in PASS_NAMES}
        totals["total"] = sum(totals[name] for name in PASS_NAMES)
        return totals

    def pass_chars(self) -> dict[str, int]:
        totals = {name: sum(b.chars for b in self.blocks_for(name)) for name in PASS_NAMES}
        totals["total"] = sum(totals[name] for name in PASS_NAMES)
        return totals

    def to_dict(self) -> dict[str, Any]:
        """JSON-serializable report; ``share_percent`` is relative to the block's pass."""
        totals = self.pass_totals()
        blocks = []
        for block in self.blocks:
            entry = block.to_dict()
            entry["share_percent"] = _share(block.tokens, totals[block.pass_name])
            blocks.append(entry)
        return {
            "session_id": self.session_id,
            "adventure_id": self.adventure_id,
            "adventure_title": self.adventure_title,
            "rule_enforcement_mode": self.rule_enforcement_mode,
            "user_message": self.user_message,
            "method": self.method,
            "chars_per_token": CHARS_PER_TOKEN,
            "notes": list(self.notes),
            "pass_totals": totals,
            "pass_chars": self.pass_chars(),
            "blocks": blocks,
        }


def _share(tokens: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(tokens * 100 / total, 2)


# --- Shared system prompt parts (used by GameTurnManager) -----------------------------


def mechanics_suffix_part(
    rule_enforcement_mode: str | None,
    *,
    disabled_features: frozenset[str] = frozenset(),
) -> PromptPart:
    """The Pass 1 rules suffix: the story variant in story mode, else the strict one."""
    text = compose_mechanics_suffix(rule_enforcement_mode, disabled=disabled_features)
    if rule_enforcement_mode == "story":
        return PromptPart(
            "mechanics_suffix_story",
            "Mechanics rules (story mode)",
            text,
        )
    return PromptPart("mechanics_suffix", "Mechanics rules", text)


def mechanics_system_parts(
    static_prompt: str,
    rule_enforcement_mode: str | None,
    *,
    disabled_features: frozenset[str] = frozenset(),
) -> tuple[PromptPart, ...]:
    """Pass 1 system prompt parts; join the non-empty texts with ``PART_SEPARATOR``."""
    static = PromptPart(STATIC_PROMPT_KEY, "Static GM prompt", static_prompt)
    return _non_empty(
        (
            static,
            mechanics_suffix_part(rule_enforcement_mode, disabled_features=disabled_features),
        )
    )


def narration_system_parts(
    narration_static_prompt: str,
    *,
    narration_style: Any,
    narrator_voice: Any,
    tts_provider: str,
    use_vocal_tags: bool,
    is_chat_mode: bool,
    silent_protagonist_rule_text: str,
    disabled_features: frozenset[str] = frozenset(),
) -> tuple[PromptPart, ...]:
    """Pass 2 system prompt parts in production order, empty parts left out."""
    vocal = prompts.get_vocal_direction_prompt(tts_provider) if use_vocal_tags else ""
    chat_suffix = prompts.GM_CHAT_NARRATION_SUFFIX if is_chat_mode else ""
    return _non_empty(
        (
            PromptPart(STATIC_PROMPT_KEY, "Static GM prompt", narration_static_prompt),
            PromptPart(
                "turn_contract", "Narration turn contract", prompts.GM_NARRATION_TURN_CONTRACT
            ),
            PromptPart(
                "mandatory_formatting",
                "Mandatory formatting",
                compose_narration_formatting(disabled=disabled_features),
            ),
            PromptPart("prose_craft", "Prose craft rules", PROSE_CRAFT_RULES),
            PromptPart(
                "narration_style", "Narration style", narration_style_rules(narration_style)
            ),
            PromptPart("narrator_voice", "Narrator persona", narrator_voice_rules(narrator_voice)),
            PromptPart("vocal_direction", "Vocal direction (TTS tags)", vocal),
            PromptPart("chat_suffix", "Chat narration suffix", chat_suffix),
            PromptPart(
                "silent_protagonist", "Silent protagonist rule", silent_protagonist_rule_text
            ),
        )
    )


def join_parts(parts: Sequence[PromptPart]) -> str:
    """The prompt text the parts form in production."""
    return PART_SEPARATOR.join(part.text for part in parts if part.text)


def _non_empty(parts: Sequence[PromptPart]) -> tuple[PromptPart, ...]:
    return tuple(part for part in parts if part.text)


# --- Static prompt breakdown -----------------------------------------------------------


def static_prompt_fields(adventure: Any, state: Any) -> list[PromptPart]:
    """The texts ``TurnLlmContextBuilder`` inserts into the static GM prompt."""
    gm = build_gm_static_context(adventure, state)
    fields = [
        PromptPart("premise", "Premise", gm.premise or "Explore and survive."),
        PromptPart("story_so_far", "Story so far (finished chapters)", gm.story_so_far),
        PromptPart("chapter", "Current chapter (description, GM brief)", gm.chapter),
        PromptPart("rules", "Adventure rules", gm.rules or "Standard RPG rules apply."),
        PromptPart(
            "walkthrough",
            "Walkthrough (active chapter guidance)",
            gm.walkthrough or "No specific walkthrough guidance available.",
        ),
        PromptPart(
            "completed_condition",
            "Win condition",
            gm.completed_condition or "No specific win condition set.",
        ),
        PromptPart(
            "gameover_condition",
            "Game over condition",
            gm.gameover_condition or "No specific game over condition set.",
        ),
        PromptPart(
            "content_rules",
            "Content rules (age rating, guidelines)",
            content_rules_block(
                getattr(adventure, "age_rating", None),
                getattr(adventure, "content_guidelines", None),
            ),
        ),
    ]
    if getattr(adventure, "is_adventure_generator", False):
        fields.append(
            PromptPart(
                "generator_instructions",
                "Adventure-generator instructions",
                prompts.ADVENTURE_GENERATOR_INSTRUCTIONS,
            )
        )
    return fields


def _overlaps(start: int, end: int, claimed: Sequence[tuple[int, int]]) -> bool:
    return any(
        start < claimed_end and claimed_start < end for claimed_start, claimed_end in claimed
    )


def _claim_span(
    prompt: str, text: str, claimed: Sequence[tuple[int, int]]
) -> tuple[int, int] | None:
    """First occurrence of ``text`` in ``prompt`` that overlaps no claimed span."""
    start = prompt.find(text)
    while start >= 0:
        end = start + len(text)
        if not _overlaps(start, end, claimed):
            return start, end
        start = prompt.find(text, start + 1)
    return None


def _remainder(prompt: str, claimed: Sequence[tuple[int, int]]) -> str:
    pieces = []
    cursor = 0
    for start, end in sorted(claimed):
        pieces.append(prompt[cursor:start])
        cursor = end
    pieces.append(prompt[cursor:])
    return "".join(pieces)


def break_static_prompt(static_prompt: str, fields: Sequence[PromptPart]) -> tuple[PromptPart, ...]:
    """Splits ``static_prompt`` into the verbatim ``fields`` and the remaining frame.

    Each non-empty field found verbatim claims one non-overlapping span (longest fields
    first, so a short field inside a long one is not taken from it). Fields that are not
    found stay in the frame. The part lengths always sum to ``len(static_prompt)``.
    """
    claimed: list[tuple[int, int]] = []
    found: dict[str, PromptPart] = {}
    for part in sorted(fields, key=lambda p: len(p.text), reverse=True):
        span = _claim_span(static_prompt, part.text, claimed) if part.text else None
        if span is None:
            continue
        claimed.append(span)
        found[part.key] = part
    frame = PromptPart(
        STATIC_FRAME_KEY, "GM frame & template boilerplate", _remainder(static_prompt, claimed)
    )
    ordered = [found[part.key] for part in fields if part.key in found]
    if sum(len(part.text) for part in ordered) + len(frame.text) != len(static_prompt):
        raise ValueError("static prompt breakdown does not add up")
    return (frame, *ordered)


# --- User message blocks ---------------------------------------------------------------


def state_block_parts(state_block: str, sheet_json: str | None) -> tuple[PromptPart, ...]:
    """CURRENT STATE as sent (stripped), with the character sheet JSON split off once."""
    text = state_block.strip()
    if not sheet_json or sheet_json not in text:
        return _non_empty((PromptPart("state_block", "CURRENT STATE block", text),))
    rest = text.replace(sheet_json, "", 1)
    return _non_empty(
        (
            PromptPart("state_block", "CURRENT STATE block (without sheet)", rest),
            PromptPart("character_sheet", "Character sheet JSON", sheet_json),
        )
    )


def pass1_user_parts(
    state_block: str,
    sheet_json: str | None,
    *,
    quests: Sequence[dict] | None,
    awards: Sequence[dict] | None,
    history: list[dict[str, str]] | None,
    user_msg: str | None,
) -> tuple[list[PromptPart], int]:
    """Pass 1 user message parts and the separator count between them.

    Mirrors ``turn_prompt_layout.build_pass1_user_prompt``; the player action is only
    measured when a user message is given.
    """
    segments: list[list[PromptPart]] = [list(state_block_parts(state_block, sheet_json))]
    extras = (
        PromptPart("open_quests", "OPEN QUESTS", f"OPEN QUESTS: {_compact(quests or [])}"),
        PromptPart(
            "available_awards", "AVAILABLE AWARDS", f"AVAILABLE AWARDS: {_compact(awards or [])}"
        ),
    )
    segments.extend([part] for part in extras)
    recent = format_recent_narration(history or [])
    if recent:
        segments.append([PromptPart("recent_narration", "Previous GM narration", recent)])
    if user_msg is not None:
        segments.append(
            [PromptPart("player_action", "PLAYER ACTION", f"PLAYER ACTION:\n{user_msg}")]
        )
    segments = [segment for segment in segments if segment]
    return [part for segment in segments for part in segment], max(0, len(segments) - 1)


def _compact(payload: object) -> str:
    return json.dumps(payload, separators=(",", ":"))


def mechanics_schema_text(model: type[BaseModel] = MechanicsIntent) -> str:
    """The compact JSON schema of the Pass 1 response model (without disabled feature fields)."""
    return json.dumps(compact_json_schema(model.model_json_schema()), separators=(",", ":"))


def character_sheet_json(avatar: Any) -> str:
    """The sheet JSON exactly as ``MemoryManager.build_state_block`` writes it."""
    if avatar is None:
        return ""
    return MemoryManager._compact_json(
        MemoryManager.build_character_sheet(avatar, include_persona=True)
    )


# --- Report assembly -------------------------------------------------------------------


def _block(part: PromptPart, pass_name: str, role: str) -> PromptBlock:
    preview = " ".join(part.text.split())[:PREVIEW_CHARS]
    return PromptBlock(
        key=part.key,
        label=part.label,
        pass_name=pass_name,
        role=role,
        chars=len(part.text),
        tokens=estimate_tokens(part.text),
        preview=preview,
    )


def _separator_block(count: int, pass_name: str, role: str) -> list[PromptBlock]:
    if count <= 0:
        return []
    text = PART_SEPARATOR * count
    part = PromptPart(f"{role}_separators", f"Separators ({role})", text)
    return [_block(part, pass_name, role)]


def _system_blocks(
    parts: Sequence[PromptPart], static_fields: Sequence[PromptPart], pass_name: str
) -> list[PromptBlock]:
    """System blocks with the static prompt part replaced by its breakdown."""
    blocks: list[PromptBlock] = []
    for part in parts:
        pieces = (part,)
        if part.key == STATIC_PROMPT_KEY:
            pieces = break_static_prompt(part.text, static_fields)
        blocks.extend(_block(piece, pass_name, "system") for piece in pieces if piece.text)
    return blocks + _separator_block(len(parts) - 1, pass_name, "system")


def _static_fields_for(ctx: Any, adventure: Any, state: Any) -> list[PromptPart]:
    fields = static_prompt_fields(adventure, state)
    mechanics_static = ctx.mechanics_static_prompt
    narration_static = ctx.narration_static_prompt
    if narration_static.startswith(mechanics_static) and len(narration_static) > len(
        mechanics_static
    ):
        language = narration_static[len(mechanics_static) :]
        fields.append(PromptPart("language_protocol", "Bable Fish language protocol", language))
    return fields


def build_prompt_budget(
    ctx: Any,
    *,
    adventure: Any,
    state: Any,
    rule_enforcement_mode: str | None = None,
    user_msg: str | None = None,
    history: list[dict[str, str]] | None = None,
    quests: Sequence[dict] | None = None,
    mechanics_awards: Sequence[dict] | None = None,
    narration_style: Any = None,
    narrator_voice: Any = None,
    tts_provider: str = "google",
    use_vocal_tags: bool = False,
    is_chat_mode: bool = False,
    silent_protagonist_rule_text: str = "",
    avatar: Any = None,
    sheet_json: str | None = None,
    session_id: str | None = None,
    adventure_title: str | None = None,
) -> PromptBudgetReport:
    """Measures every Pass 1 / Pass 2 prompt block of the turn described by ``ctx``.

    ``ctx`` is a ``TurnLlmContext``. ``history`` defaults to ``ctx.history``,
    ``mechanics_awards`` to ``ctx.mechanics_awards``; ``sheet_json`` is derived from
    ``avatar`` when not given. Pass 2 covers the system prompt and the CURRENT STATE;
    the turn resolution and chat history depend on the outcome and are not measured.
    """
    static_fields = _static_fields_for(ctx, adventure, state)
    sheet = sheet_json if sheet_json is not None else character_sheet_json(avatar)
    awards = ctx.mechanics_awards if mechanics_awards is None else mechanics_awards

    disabled_features = getattr(ctx, "disabled_features", frozenset())
    pass1_parts = mechanics_system_parts(
        ctx.mechanics_static_prompt,
        rule_enforcement_mode,
        disabled_features=disabled_features,
    )
    pass1 = _system_blocks(pass1_parts, static_fields, "pass1")
    schema = PromptPart(
        "mechanics_schema",
        "Pass 1 response schema",
        mechanics_schema_text(getattr(ctx, "mechanics_intent_model", MechanicsIntent)),
    )
    pass1.append(_block(schema, "pass1", "schema"))
    user_parts, separators = pass1_user_parts(
        ctx.mechanics_state_block,
        sheet,
        quests=quests,
        awards=awards,
        history=ctx.history if history is None else history,
        user_msg=user_msg,
    )
    pass1.extend(_block(part, "pass1", "user") for part in user_parts)
    pass1.extend(_separator_block(separators, "pass1", "user"))

    pass2_parts = narration_system_parts(
        ctx.narration_static_prompt,
        narration_style=narration_style,
        narrator_voice=narrator_voice,
        tts_provider=tts_provider,
        use_vocal_tags=use_vocal_tags,
        is_chat_mode=is_chat_mode,
        silent_protagonist_rule_text=silent_protagonist_rule_text,
        disabled_features=disabled_features,
    )
    pass2 = _system_blocks(pass2_parts, static_fields, "pass2")
    state_parts = state_block_parts(ctx.narration_state_block, sheet)
    pass2.extend(_block(part, "pass2", "user") for part in state_parts)

    return PromptBudgetReport(
        blocks=tuple(pass1 + pass2),
        session_id=session_id,
        adventure_id=getattr(adventure, "id", None),
        adventure_title=adventure_title or getattr(adventure, "title", None),
        rule_enforcement_mode=rule_enforcement_mode,
        user_message=user_msg,
        notes=(
            "Pass 2 lists the system prompt and the CURRENT STATE block; the turn "
            "resolution, reminders and chat history depend on the turn outcome.",
        ),
    )
