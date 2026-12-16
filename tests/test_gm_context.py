"""Scoped Game Master context (docs/specs/gm_context.md): premise, active chapter, region."""

from __future__ import annotations

from types import SimpleNamespace

from backend.engine.turn.gm_context import (
    build_gm_static_context,
    chapter_scoped,
    in_chapter_scope,
    premise_text,
    region_scene_ids,
    region_scenes,
)
from backend.engine.turn.turn_llm_pipeline import TurnLlmContextBuilder
from backend.engine.turn.turn_manager import GameTurnManager
from backend.engine.turn.unlock_rules_prompt import build_unlock_rules_prompt_block
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene
from tests.test_game_loop import _seed_game_context

STORY_TEXT = "SECRET STORY TEXT: the mayor sinks the boats for the insurance."
PLOT = "WHOLE PLOT: chapter three reveals that the mayor is the saboteur."
PREMISE = "A rainy harbour town; {hero} must find out who sinks the fishing boats."

CHAPTERS = [
    {
        "id": "SEQ_ARRIVAL",
        "order": 1,
        "title": "Arrival",
        "description": "The ferry docks at dusk.",
        "gm_brief": "BRIEF ONE: the harbour master lies about the logbook.",
        "walkthrough": "Talk to the harbour master.",
        "on_end_sequence_text": "The logbook was forged.",
    },
    {
        "id": "SEQ_WRECK",
        "order": 2,
        "title": "The Wreck",
        "description": "A trawler lies broken on the rocks.",
        "gm_brief": "BRIEF TWO: {hero} may learn the hull was cut.",
        "walkthrough": "Dive to the wreck.",
    },
    {
        "id": "SEQ_MAYOR",
        "order": 3,
        "title": "The Mayor",
        "description": "The town hall stays lit all night.",
        "gm_brief": "BRIEF THREE: the mayor is the saboteur.",
        "walkthrough": "Confront the mayor.",
    },
]


def _adventure(**fields) -> SimpleNamespace:
    base = {
        "premise": PREMISE,
        "plot": PLOT,
        "original_prompt": STORY_TEXT,
        "rules": "Rules.",
        "gameover_condition": "",
        "completed_condition": "",
        "sequences": CHAPTERS,
        "sequence_progression_mode": "linear",
        "generation_strictness": "",
    }
    return SimpleNamespace(**{**base, **fields})


def _state(active: str | None = "SEQ_WRECK", **fields) -> SimpleNamespace:
    base = {
        "active_sequence_id": active,
        "entity_states": {"__hero__": {"name": "Ines", "role": "Diver"}},
        "plot": PLOT,
        "rules": None,
        "gameover_condition": None,
        "completed_condition": None,
    }
    return SimpleNamespace(**{**base, **fields})


def test_static_context_has_premise_and_active_chapter_only():
    # Act
    gm = build_gm_static_context(_adventure(), _state())

    # Assert
    assert gm.premise == "A rainy harbour town; Ines must find out who sinks the fishing boats."
    assert "The Wreck" in gm.chapter
    assert "BRIEF TWO: Ines may learn the hull was cut." in gm.chapter
    assert "A trawler lies broken" in gm.chapter
    assert gm.walkthrough.endswith("Dive to the wreck.")
    combined = " ".join(vars(gm).values())
    for secret in ("BRIEF ONE", "BRIEF THREE", "SECRET STORY TEXT", "WHOLE PLOT", "Confront"):
        assert secret not in combined


def test_story_so_far_lists_finished_chapters_in_linear_mode():
    # Act
    linear = build_gm_static_context(_adventure(), _state())
    dynamic = build_gm_static_context(_adventure(sequence_progression_mode="dynamic"), _state())
    first = build_gm_static_context(_adventure(), _state(active="SEQ_ARRIVAL"))

    # Assert
    assert "- Arrival: The logbook was forged." in linear.story_so_far
    assert "The Mayor" not in linear.story_so_far
    assert dynamic.story_so_far == ""
    assert first.story_so_far == ""


def test_premise_falls_back_to_the_plot_only_when_missing():
    # Act / Assert
    assert premise_text(_adventure(), _state()) == PREMISE
    assert premise_text(_adventure(premise=""), _state()) == PLOT
    assert premise_text(_adventure(premise=None), _state(plot=None)) == PLOT


def test_quests_and_awards_are_scoped_to_the_chapter():
    # Arrange
    quests = [
        {"id": "GLOBAL"},
        {"id": "Q1", "sequence_id": "SEQ_ARRIVAL"},
        {"id": "Q2", "sequence_id": "SEQ_WRECK"},
        {"id": "Q3", "sequence_id": "SEQ_MAYOR"},
        {"id": "UNKNOWN", "sequence_id": "SEQ_GONE"},
    ]

    # Act
    linear = [q["id"] for q in chapter_scoped(quests, _adventure(), _state())]
    dynamic = [
        q["id"]
        for q in chapter_scoped(quests, _adventure(sequence_progression_mode="dynamic"), _state())
    ]

    # Assert
    assert linear == ["GLOBAL", "Q1", "Q2", "UNKNOWN"]
    assert dynamic == ["GLOBAL", "Q2", "UNKNOWN"]
    assert in_chapter_scope({"sequence_id": "SEQ_WRECK"}, _adventure(sequences=[]), _state())


def _scene(sid: str, section: str | None) -> SimpleNamespace:
    return SimpleNamespace(id=sid, section_id=section, label=sid)


def test_region_scope_uses_the_current_scenes_region():
    # Arrange
    scenes = [_scene("DOCK", "HARBOUR"), _scene("PIER", "HARBOUR"), _scene("HALL", "TOWN")]
    exits = [SimpleNamespace(to_scene_id="HALL")]

    # Act / Assert
    assert region_scene_ids(scenes, "DOCK") == {"DOCK", "PIER"}
    assert region_scene_ids([_scene("CAVE", None)], "CAVE") is None
    assert [s.id for s in region_scenes(scenes, "DOCK", [])] == ["DOCK", "PIER"]
    assert [s.id for s in region_scenes(scenes, "DOCK", exits)] == ["DOCK", "PIER", "HALL"]


def test_unlock_rules_list_only_locks_of_the_region():
    # Arrange
    scenes = [_scene("DOCK", "HARBOUR"), _scene("PIER", "HARBOUR"), _scene("HALL", "TOWN")]
    near = WorldEntity(
        id="NET_CHEST",
        entity_type="OBJECT",
        item_type="CONTAINER",
        name="Net chest",
        current_scene_id="PIER",
        metadata_json={"rule_to_unlock": "Fisher trusts the hero"},
    )
    far = WorldEntity(
        id="MAYOR_SAFE",
        entity_type="OBJECT",
        item_type="CONTAINER",
        name="Mayor's safe",
        current_scene_id="HALL",
        metadata_json={"rule_to_unlock": "The mayor confesses"},
    )
    far_exit = WorldExit(
        from_scene_id="HALL", to_scene_id="HALL", is_locked=True, rule_to_unlock="Night falls"
    )

    # Act
    block = build_unlock_rules_prompt_block([near, far], [far_exit], scenes, {}, "DOCK")

    # Assert
    assert "SOFT UNLOCK RULES (CURRENT REGION)" in block
    assert "NET_CHEST" in block
    assert "MAYOR_SAFE" not in block
    assert "Night falls" not in block


async def test_turn_prompts_never_carry_story_text_plot_or_later_chapters(setup_test_db):
    # Arrange
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        user, adv, _avatar, state = await _seed_game_context(db)
        adv.original_prompt = STORY_TEXT
        adv.plot = PLOT
        adv.premise = PREMISE
        adv.sequences = CHAPTERS
        adv.quests = [
            {"id": "Q_NOW", "title": "Raise the net", "sequence_id": "SEQ_WRECK"},
            {"id": "Q_LATER", "title": "Search the town hall", "sequence_id": "SEQ_MAYOR"},
        ]
        state.quests = adv.quests
        state.active_sequence_id = "SEQ_WRECK"
        db.add(
            WorldScene(
                id="START", session_id=state.session_id, label="Dock", description="Wet planks."
            )
        )
        await db.commit()

        manager = GameTurnManager(db, state.session_id, user)
        assert await manager.initialize()

        # Act
        ctx = await TurnLlmContextBuilder(manager).build_context(
            user_msg="I look around.", language=None
        )
        quests = [q["id"] for q in manager._build_mechanics_quests()]

    # Assert
    for prompt in (ctx.mechanics_system_prompt, ctx.narration_static_prompt):
        assert "rainy harbour town" in prompt
        assert "BRIEF TWO" in prompt
        assert "STORY SO FAR" in prompt
        for secret in ("SECRET STORY TEXT", "WHOLE PLOT", "BRIEF ONE", "BRIEF THREE"):
            assert secret not in prompt
    assert quests == ["Q_NOW"]
