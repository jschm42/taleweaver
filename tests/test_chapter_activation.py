"""Chapter activation: scene entry, tw.sequences.clear() and the chapter a session opens with."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.chat_snapshot import apply_pending_sequence_progress
from backend.api.routes.adventures.sessions import start_session_for_template
from backend.core.world_validator import validate_adventure
from backend.crud.crud_player_sessions import build_sequence_progress
from backend.engine.debug_commands.navigation_commands import DEBUG_GOTO_MARKER
from backend.engine.rules.walkthrough_unlocks import walkthrough_status
from backend.engine.scripting.context import GameContext
from backend.engine.sessions.active_sequence import (
    CLEARED_VAR,
    PENDING_ENTRY_KEY,
    active_sequence,
    note_scene_entry,
)
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.sequence_progress import (
    apply_sequence_changeset,
    evaluate_sequence_progress,
)
from backend.engine.turn.gm_context import build_gm_static_context
from backend.engine.turn.sequence_hooks import completed_since, open_sequence_id
from backend.engine.turn.turn_manager import GameTurnManager
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.chat import ChatMessage
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldExit, WorldScene
from tests.conftest import TestSessionLocal

SEQ_A = {"id": "SEQ_A", "title": "A", "order": 1, "activation_scene_id": "ROOM_A",
         "guard_expression": "tw.vars.get('a_done') == 1", "walkthrough": "Solve A.",
         "gm_brief": "Secret of A."}  # fmt: skip
SEQ_B = {"id": "SEQ_B", "title": "B", "order": 2, "activation_scene_id": "ROOM_B",
         "guard_expression": "tw.vars.get('b_done') == 1", "start_cutscene_id": "CUT_B"}  # fmt: skip


def _adventure(mode="dynamic", sequences=None):
    return SimpleNamespace(
        id="adv", sequences=sequences or [SEQ_A, SEQ_B], sequence_progression_mode=mode,
        premise="A house.", plot="", rules="", completed_condition="Win.", gameover_condition="",
        generation_strictness=None,
    )  # fmt: skip


def _state(active=None, scene="HALL", **script_vars):
    return SessionState(
        session_id="s", active_sequence_id=active, active_sequence_order=1, current_scene_id=scene,
        entity_states={"__script_vars__": script_vars},
    )  # fmt: skip


def _enter(state, scene_id):
    state.current_scene_id = scene_id
    note_scene_entry(state, scene_id)


def _context(state, mode="dynamic"):
    return GameContext(
        active_sequence_id=state.active_sequence_id,
        sequences=[SEQ_A, SEQ_B],
        sequence_progression_mode=mode,
        script_vars=dict(state.entity_states.get("__script_vars__", {})),
    )


async def _run(state, script, mode="dynamic", avatar=None, saver=None, adventure=None):
    context = _context(state, mode)
    script(context.sequences)
    return await apply_sequence_changeset(
        adventure or _adventure(mode), state, avatar, context.changeset, message_saver=saver
    )


# --- Activation scenes (#256) ----------------------------------------------------------


def test_entering_an_activation_scene_replaces_the_active_chapter():
    # Arrange
    state, avatar = _state("SEQ_A", "ROOM_A"), Avatar(id="av", exp=0)
    open_id = open_sequence_id(state)

    # Act
    _enter(state, "ROOM_B")
    messages = evaluate_sequence_progress(_adventure(), state, avatar)

    # Assert: switched, A is neither completed nor rewarded, and B's cut-scene is queued
    assert messages == ["New Sequence unlocked: B"]
    assert state.active_sequence_id == "SEQ_B"
    assert completed_since(state, open_id) is None
    assert state.entity_states["__cutscene__"]["queue"][0]["id"] == "CUT_B"
    assert PENDING_ENTRY_KEY not in state.entity_states


def test_a_chapter_left_behind_starts_again_but_a_completed_one_does_not():
    # Arrange
    open_state, done_state = _state("SEQ_B"), _state("SEQ_B", __seq_completed_SEQ_A__=True)

    # Act
    for state in (open_state, done_state):
        _enter(state, "ROOM_A")
        evaluate_sequence_progress(_adventure(), state, Avatar(id="av", exp=0))

    # Assert
    assert open_state.active_sequence_id == "SEQ_A"
    assert done_state.active_sequence_id == "SEQ_B"


async def test_a_chapter_started_by_script_stays_active_in_another_activation_scene():
    # Arrange: the scene's on_enter_scene script runs after the entry
    state = _state("SEQ_A")
    _enter(state, "ROOM_A")

    # Act
    await _run(state, lambda seq: seq.start("SEQ_B"))
    messages = evaluate_sequence_progress(_adventure(), state, Avatar(id="av", exp=0))

    # Assert
    assert messages == []
    assert state.active_sequence_id == "SEQ_B"


def test_completion_on_entry_comes_before_the_switch():
    # Arrange: A ends in the scene that activates B
    ends_in_b = {**SEQ_A, "guard_expression": "", "required_scene_id": "ROOM_B", "exp_reward": 5}
    state, avatar = _state("SEQ_A"), Avatar(id="av", exp=0)
    _enter(state, "ROOM_B")

    # Act
    messages = evaluate_sequence_progress(
        _adventure(sequences=[ends_in_b, SEQ_B]), state, avatar, new_scene_id="ROOM_B"
    )

    # Assert
    assert messages == ["Sequence completed: A (+5 XP)", "New Sequence unlocked: B"]
    assert completed_since(state, "SEQ_A") == "SEQ_A"


def test_linear_mode_ignores_activation_scenes():
    # Arrange
    state = _state("SEQ_A")
    _enter(state, "ROOM_B")

    # Act / Assert
    assert evaluate_sequence_progress(_adventure("linear"), state, Avatar(id="av", exp=0)) == []
    assert state.active_sequence_id == "SEQ_A"


async def test_snapshot_load_leaves_the_activation_to_the_next_turn():
    # Arrange
    state = _state("SEQ_A")
    _enter(state, "ROOM_B")

    # Act
    changed = await apply_pending_sequence_progress(
        AsyncMock(), state, _adventure(), Avatar(id="av", exp=0), None
    )

    # Assert: the start hooks need a turn
    assert changed is False
    assert state.active_sequence_id == "SEQ_A"
    assert state.entity_states[PENDING_ENTRY_KEY] == "ROOM_B"


# --- Activation guards (#263) ----------------------------------------------------------

AFTER_A = {**SEQ_B, "activation_guard_expression": "tw.sequences.is_completed('SEQ_A')"}


@pytest.mark.parametrize(
    ("guard", "script_vars", "active"),
    [
        ("tw.sequences.is_completed('SEQ_A')", {}, "SEQ_A"),
        ("tw.sequences.is_completed('SEQ_A')", {"__seq_completed_SEQ_A__": True}, "SEQ_B"),
        ("tw.vars.get('permit') == 1", {"permit": 1}, "SEQ_B"),
        ("tw.no_such_thing.at_all()", {}, "SEQ_A"),
        ("  ", {}, "SEQ_B"),
    ],
)
def test_activation_guard_decides_when_the_scene_is_entered(guard, script_vars, active):
    # Arrange
    adventure = _adventure(sequences=[SEQ_A, {**SEQ_B, "activation_guard_expression": guard}])
    state = _state("SEQ_A", **script_vars)
    _enter(state, "ROOM_B")

    # Act: once with the turn's script context, the entry is used up either way
    evaluate_sequence_progress(
        adventure, state, Avatar(id="av", exp=0), script_context=_context(state)
    )

    # Assert
    assert state.active_sequence_id == active
    assert PENDING_ENTRY_KEY not in state.entity_states


def test_a_failed_guard_lets_the_next_chapter_of_the_scene_start():
    # Arrange
    fallback = {"id": "SEQ_C", "title": "C", "order": 3, "activation_scene_id": "ROOM_B"}
    state = _state(None)
    _enter(state, "ROOM_B")

    # Act
    messages = evaluate_sequence_progress(
        _adventure(sequences=[AFTER_A, fallback]), state, Avatar(id="av", exp=0)
    )

    # Assert
    assert messages == ["New Sequence unlocked: C"]


def test_guard_after_a_completion_waits_for_the_end_hooks():
    # Arrange: A ends in B's scene; the context still describes the state before that
    ends_in_b = {**SEQ_A, "guard_expression": "", "required_scene_id": "ROOM_B"}
    adventure = _adventure(sequences=[ends_in_b, AFTER_A])
    state, avatar = _state("SEQ_A"), Avatar(id="av", exp=0)
    _enter(state, "ROOM_B")

    # Act
    first = evaluate_sequence_progress(adventure, state, avatar, script_context=_context(state))
    second = evaluate_sequence_progress(adventure, state, avatar, script_context=_context(state))

    # Assert
    assert first == ["Sequence completed: A"]
    assert second == ["New Sequence unlocked: B"]


async def test_scripts_start_a_chapter_without_its_activation_guard():
    # Arrange
    state = _state("SEQ_A")

    # Act
    await _run(
        state, lambda seq: seq.start("SEQ_B"), adventure=_adventure(sequences=[SEQ_A, AFTER_A])
    )

    # Assert
    assert state.active_sequence_id == "SEQ_B"


# --- tw.sequences.clear() (#254) -------------------------------------------------------


@pytest.mark.parametrize("mode", ["dynamic", "linear"])
async def test_clear_is_persistent_and_completes_nothing(mode):
    # Arrange: the protagonist stands in the active chapter's activation scene
    state, avatar, saver = _state("SEQ_B", "ROOM_B"), Avatar(id="av", exp=0), AsyncMock()
    _enter(state, "ROOM_B")

    # Act
    messages = await _run(state, lambda seq: seq.clear(), mode, avatar, saver)
    later = evaluate_sequence_progress(_adventure(mode), state, avatar)

    # Assert
    assert (messages, later, avatar.exp) == ([], [], 0)
    saver.assert_not_awaited()
    assert state.active_sequence_id is None
    assert _context(state, mode).sequences.get_active_id() is None
    assert _context(state, mode).sequences.is_completed("SEQ_B") is False
    assert AdventureLogic.resolve_active_sequence(_adventure(mode), state) is None


async def test_a_cleared_chapter_can_start_again():
    # Arrange
    state = _state("SEQ_B")
    await _run(state, lambda seq: seq.clear(), "linear")

    # Act
    await _run(state, lambda seq: seq.start("SEQ_B"), "linear")

    # Assert
    assert state.active_sequence_id == "SEQ_B"
    assert CLEARED_VAR not in state.entity_states["__script_vars__"]


async def test_order_of_clear_with_start_and_end_in_one_script():
    # Arrange
    started, ended, end_after = _state("SEQ_A"), _state("SEQ_A"), _state("SEQ_A")

    # Act
    await _run(started, lambda seq: (seq.clear(), seq.start("SEQ_B")))
    await _run(ended, lambda seq: (seq.end(), seq.clear()), "linear")
    await _run(end_after, lambda seq: (seq.clear(), seq.end()))

    # Assert
    assert started.active_sequence_id == "SEQ_B"
    assert ended.active_sequence_id is None
    assert _context(ended).sequences.is_completed("SEQ_A") is True
    assert end_after.active_sequence_id is None
    assert _context(end_after).sequences.is_completed("SEQ_A") is False


async def test_ending_without_advance_in_linear_mode_does_not_return_to_chapter_one():
    # Arrange
    state = _state("SEQ_B")

    # Act
    await _run(state, lambda seq: seq.end(advance=False), "linear")

    # Assert
    assert active_sequence(_adventure("linear"), state) is None


# --- No active chapter -----------------------------------------------------------------


def test_game_master_and_walkthrough_know_no_chapter_when_none_is_active():
    # Arrange
    state = _state(None)

    # Act
    context = build_gm_static_context(_adventure(), state)
    status = walkthrough_status(_adventure(), state, free=True)

    # Assert
    assert (context.chapter, context.walkthrough) == ("", "")
    assert context.completed_condition == "Win."
    assert status == {"current": None, "current_revealed": False}


def test_session_list_shows_completed_dynamic_chapters_without_order():
    # Act
    progress = build_sequence_progress(
        [SEQ_A, SEQ_B], False, None, "active",
        dynamic=True, script_vars={"__seq_completed_SEQ_B__": True},
    )  # fmt: skip

    # Assert
    assert [(s.completed, s.active) for s in progress] == [(False, False), (True, False)]


# --- Session start (#255) --------------------------------------------------------------


async def _start(db, mode, sequences, init_script=""):
    user = User(username="author", hashed_password="x", role="admin")
    db.add(user)
    await db.flush()
    db.add(
        AdventureTemplate(
            id="tpl", owner_id=user.id, title="Hub", is_ready=True, sequences=sequences,
            original_manifest={"sequence_progression_mode": mode, "init_script": init_script,
                               "scripts": []},
        )
    )  # fmt: skip
    db.add_all(
        WorldScene(id=sid, template_id="tpl", label=sid, description=sid)
        for sid in ("START", "ROOM_B")
    )
    db.add(WorldExit(template_id="tpl", from_scene_id="START", to_scene_id="ROOM_B", label="door"))
    await db.commit()
    game_id = (await start_session_for_template("tpl", db, user))["game_id"]
    state = (
        await db.execute(select(SessionState).where(SessionState.session_id == game_id))
    ).scalar_one()
    rows = (
        await db.execute(select(ChatMessage.content).where(ChatMessage.session_id == game_id))
    ).scalars()
    return user, state, list(rows)


START_A = {**SEQ_A, "on_start_sequence_text": "A begins."}
GUARDED_A = {**START_A, "activation_scene_id": "START",
             "activation_guard_expression": "tw.vars.get('ready') == 1"}  # fmt: skip
START_B = {**SEQ_B, "on_start_sequence_text": "B begins.",
           "on_start_sequence_script": "tw.vars.set('b_started', 1)"}  # fmt: skip


@pytest.mark.parametrize(
    ("mode", "sequences", "init_script", "active", "text"),
    [
        ("dynamic", [START_A, START_B], "", None, None),
        ("linear", [START_A, START_B], "", "SEQ_A", "A begins."),
        ("dynamic", [START_A, {**START_B, "activation_scene_id": "START"}], "", "SEQ_B", "B begins."),
        ("dynamic", [START_A, START_B], "tw.sequences.start('SEQ_B')", "SEQ_B", "B begins."),
        ("linear", [START_A, START_B], "tw.sequences.clear()", None, None),
        ("dynamic", [GUARDED_A, START_B], "", None, None),
        ("dynamic", [GUARDED_A, START_B], "tw.vars.set('ready', 1)", "SEQ_A", "A begins."),
        ("dynamic", [GUARDED_A, {**START_B, "activation_scene_id": "START"}], "", "SEQ_B", "B begins."),
        ("dynamic", [GUARDED_A, START_B], "tw.vars.set('ready', 1)\ntw.sequences.clear()", None, None),
        ("linear", [GUARDED_A, START_B], "", "SEQ_A", "A begins."),
    ],
)  # fmt: skip
async def test_opening_chapter_of_a_new_session(mode, sequences, init_script, active, text):
    async with TestSessionLocal() as db:
        # Act
        _user, state, messages = await _start(db, mode, sequences, init_script)

        # Assert
        assert state.active_sequence_id == active
        shown = active_sequence(_adventure(mode, sequences), state)
        assert (shown or {}).get("id") == active
        assert [m for m in messages if m.endswith("begins.")] == ([text] if text else [])


async def test_debug_goto_into_an_activation_scene_runs_the_start_hooks(monkeypatch):
    async with TestSessionLocal() as db:
        # Arrange
        user, state, _messages = await _start(db, "dynamic", [START_A, START_B])
        manager = GameTurnManager(db, state.session_id, user)
        assert await manager.initialize()

        monkeypatch.setattr("backend.core.config.settings.TALEWEAVER_DEBUG_ENABLED", True)

        # Act
        chunks = [c async for c in manager.process_turn("/debug goto ROOM_B")]

        # Assert
        assert DEBUG_GOTO_MARKER not in "".join(chunks)
        assert manager.state.current_scene_id == "ROOM_B"
        assert manager.state.active_sequence_id == "SEQ_B"
        assert manager.state.entity_states["__script_vars__"]["b_started"] == 1
        assert "B begins." in "".join(chunks)


# --- Validation ------------------------------------------------------------------------


def _never_starts(sequences, mode="dynamic", **adventure):
    payload = {
        "adventure": {"title": "T", "sequences": sequences, "sequence_progression_mode": mode,
                      **adventure},
        "scenes": [{"id": "HALL", "label": "Hall"}], "exits": [], "npcs": [], "objects": [],
    }  # fmt: skip
    codes = [f for f in validate_adventure(payload) if f.code == "dynamic_chapter_never_starts"]
    return [f.context["sequence_id"] for f in codes]


def test_validation_lists_dynamic_chapters_nothing_starts():
    # Arrange
    waiting = {**SEQ_A, "activation_scene_id": ""}

    # Act / Assert
    assert _never_starts([waiting, SEQ_B]) == ["SEQ_A"]
    assert _never_starts([waiting, SEQ_B], mode="linear") == []
    assert _never_starts([waiting], init_script="tw.sequences.start('SEQ_A')") == []
    assert _never_starts([waiting], init_script='tw.sequence.start("seq_a")') == []
    assert _never_starts([waiting], init_script="tw.sequences.start(next_id)") == []
    stale = {"init_script": "tw.sequences.start('SEQ_A')"}
    assert _never_starts([waiting], original_manifest=stale) == ["SEQ_A"]


def test_validation_checks_the_syntax_of_an_activation_guard():
    # Arrange
    payload = {"adventure": {"title": "T", "sequences": [
        {**SEQ_A, "activation_guard_expression": "tw.vars.get("}, AFTER_A]}}  # fmt: skip

    # Act
    findings = [f for f in validate_adventure(payload) if "activation_guard" in str(f.model_dump())]

    # Assert
    assert [f.context["sequence_id"] for f in findings] == ["SEQ_A"]
