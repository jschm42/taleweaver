"""Tests for the per-block prompt token budget (backend.engine.turn.prompt_token_budget)."""

import json
import math

import pytest

from backend.core import prompts
from backend.core.narration_styles import narration_style_rules
from backend.core.narrator_voices import narrator_voice_rules
from backend.core.prose_craft import PROSE_CRAFT_RULES
from backend.engine.turn.prompt_token_budget import (
    PromptPart,
    break_static_prompt,
    build_prompt_budget,
    character_sheet_json,
    estimate_tokens,
    join_parts,
    mechanics_schema_text,
    mechanics_suffix_part,
    mechanics_system_parts,
    narration_system_parts,
)
from backend.engine.turn.turn_llm_pipeline import TurnLlmContextBuilder
from backend.engine.turn.turn_manager import GameTurnManager
from backend.engine.turn.turn_prompt_layout import build_pass1_user_prompt
from tests.test_game_loop import _seed_game_context

STORY_TEXT = "A lighthouse keeper hunts the thief of the last lamp on a stormy coast. " * 5


def test_estimate_tokens_rounds_up_and_handles_empty():
    assert estimate_tokens("") == 0
    assert estimate_tokens("a") == 1
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("abcde") == 2


def test_mechanics_suffix_switches_to_story_mode():
    assert mechanics_suffix_part("story").text == prompts.GM_STORY_MECHANICS_SUFFIX
    assert mechanics_suffix_part("strict").text == prompts.GM_MECHANICS_SUFFIX
    assert mechanics_suffix_part(None).text == prompts.GM_MECHANICS_SUFFIX


def test_mechanics_system_parts_join_matches_production():
    parts = mechanics_system_parts("STATIC", "strict")
    assert join_parts(parts) == "STATIC\n\n" + prompts.GM_MECHANICS_SUFFIX


def test_narration_system_parts_omit_empty_and_keep_order():
    parts = narration_system_parts(
        "STATIC",
        narration_style=None,
        narrator_voice=None,
        tts_provider="google",
        use_vocal_tags=False,
        is_chat_mode=False,
        silent_protagonist_rule_text="",
    )
    expected = [
        "STATIC",
        prompts.GM_NARRATION_TURN_CONTRACT,
        prompts.GM_NARRATION_MANDATORY_FORMATTING,
        PROSE_CRAFT_RULES,
        narration_style_rules(None),
        narrator_voice_rules(None),
    ]
    assert all(part.text for part in parts)
    assert join_parts(parts) == "\n\n".join(text for text in expected if text)
    keys = {part.key for part in parts}
    assert not keys & {"vocal_direction", "chat_suffix", "silent_protagonist"}


def test_narration_system_parts_include_optional_parts():
    parts = narration_system_parts(
        "STATIC",
        narration_style=None,
        narrator_voice=None,
        tts_provider="google",
        use_vocal_tags=True,
        is_chat_mode=True,
        silent_protagonist_rule_text="SILENT",
    )
    keys = [part.key for part in parts]
    assert keys[-3:] == ["vocal_direction", "chat_suffix", "silent_protagonist"]
    assert parts[-1].text == "SILENT"


def test_break_static_prompt_sums_to_prompt_length():
    prompt = "HEAD plot-text MID story story-text TAIL missing"
    fields = [
        PromptPart("story_text", "Story", "story story-text"),
        PromptPart("plot", "Plot", "plot-text"),
        PromptPart("absent", "Absent", "not in prompt"),
        PromptPart("empty", "Empty", ""),
    ]
    parts = break_static_prompt(prompt, fields)
    keys = [part.key for part in parts]
    assert keys == ["static_frame", "story_text", "plot"]
    assert sum(len(part.text) for part in parts) == len(prompt)


def test_break_static_prompt_does_not_count_nested_field_twice():
    prompt = "X storyABC Y"
    fields = [PromptPart("story", "Story", "storyABC"), PromptPart("abc", "ABC", "ABC")]
    parts = break_static_prompt(prompt, fields)
    assert [part.key for part in parts] == ["static_frame", "story"]
    assert sum(len(part.text) for part in parts) == len(prompt)


@pytest.mark.asyncio
async def test_budget_for_real_turn_context(setup_test_db):
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        user, adv, _avatar, _state = await _seed_game_context(db)
        adv.original_prompt = STORY_TEXT
        adv.plot = "Find the stolen lamp before dawn."
        adv.premise = "A stormy coast; the last lamp is gone."
        await db.commit()

        manager = GameTurnManager(db, "session-1", user)
        assert await manager.initialize()
        ctx = await TurnLlmContextBuilder(manager).build_context(
            user_msg="I look around.", language=None
        )
        quests = manager._build_mechanics_quests()
        report = build_prompt_budget(
            ctx,
            adventure=manager.adventure,
            state=manager.state,
            rule_enforcement_mode=manager.adventure.rule_enforcement_mode,
            user_msg="I look around.",
            quests=quests,
            avatar=manager.avatar,
            session_id="session-1",
        )

        pass1 = {b.key: b for b in report.blocks_for("pass1")}
        pass2 = {b.key: b for b in report.blocks_for("pass2")}
        assert pass1 and pass2

        schema = mechanics_schema_text(ctx.mechanics_intent_model)
        assert pass1["mechanics_schema"].tokens == math.ceil(len(schema) / 4)
        assert 1500 < pass1["mechanics_schema"].tokens < 3500

        # The story text and the plot never reach the GM; the premise does.
        assert "story_text" not in pass1 and "plot" not in pass1
        assert pass1["premise"].chars == len(manager.adventure.premise)
        assert pass2["premise"].chars == len(manager.adventure.premise)
        assert STORY_TEXT.strip() not in ctx.mechanics_static_prompt
        assert manager.adventure.plot not in ctx.mechanics_static_prompt

        sheet = character_sheet_json(manager.avatar)
        for blocks in (pass1, pass2):
            assert blocks["character_sheet"].chars == len(sheet)
            assert blocks["state_block"].chars >= 0

        mechanics_prompt = join_parts(
            mechanics_system_parts(
                ctx.mechanics_static_prompt,
                manager.adventure.rule_enforcement_mode,
                disabled_features=ctx.disabled_features,
            )
        )
        user_prompt = build_pass1_user_prompt(
            ctx.mechanics_state_block,
            "I look around.",
            ctx.history,
            extra_blocks=(
                f"OPEN QUESTS: {manager._compact_json(quests)}",
                f"AVAILABLE AWARDS: {manager._compact_json(ctx.mechanics_awards)}",
            ),
        )
        expected_pass1 = len(mechanics_prompt) + len(schema) + len(user_prompt)
        assert report.pass_chars()["pass1"] == expected_pass1

        narration_prompt = join_parts(
            narration_system_parts(
                ctx.narration_static_prompt,
                narration_style=None,
                narrator_voice=None,
                tts_provider="google",
                use_vocal_tags=False,
                is_chat_mode=False,
                silent_protagonist_rule_text="",
                disabled_features=ctx.disabled_features,
            )
        )
        expected_pass2 = len(narration_prompt) + len(ctx.narration_state_block.strip())
        assert report.pass_chars()["pass2"] == expected_pass2

        data = json.loads(json.dumps(report.to_dict()))
        for pass_name in ("pass1", "pass2"):
            shares = [b["share_percent"] for b in data["blocks"] if b["pass"] == pass_name]
            assert sum(shares) == pytest.approx(100, abs=0.5)
        totals = report.pass_totals()
        assert totals["total"] == totals["pass1"] + totals["pass2"]
