"""Dice checks on dialog options and in scripts: odds before the choice, roll, consequences."""

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from backend.api.routes.adventures.dialog_service import DialogChoiceResolver
from backend.engine.agent.agent_dialog import _options_text
from backend.engine.checks.dialog_checks import answerable_dialog, open_dialog_view
from backend.engine.checks.state import CHECKS_KEY, force_next_die
from backend.engine.scripting.context import GameContext
from backend.engine.scripting.dialog import pending_dialog
from backend.engine.scripting.dialog_tree import normalize_tree
from backend.engine.scripting.runner import ScriptRunner
from backend.engine.turn.turn_manager import GameTurnManager
from backend.models.chat import ChatMessage
from tests.conftest import TestSessionLocal
from tests.test_game_loop import _seed_game_context

INIT_SCRIPT = """
def gate_answer(index):
    check = dialog_choice.get('check')
    tw.vars.set('answer', check['grade'] if check else 'none')

def talk_ended(path):
    tw.vars.set('path', [step['node'] for step in path])
"""
OPEN_GATE = """
tw.dialog.choose('Halt!', [
    {'label': 'I belong to the delivery.', 'check': {
        'stat': 'charisma', 'difficulty': 'medium',
        'bonuses': [{'label': 'Forged papers', 'value': 2, 'if': "tw.player.has_item('PASS')"},
                    {'label': 'Muddy boots', 'value': -2}]}},
    {'label': 'I climb the wall.', 'check': {'stat': 'dexterity', 'difficulty': 'easy'}},
    'I will come back tomorrow.',
], on_choice='gate_answer', speaker='Brom')
"""
OPEN_TREE = """
tw.dialog.tree({'nodes': {
    'start': {'npc_text': 'Well?', 'responses': [
        {'text': 'Trust me.', 'next_node': 'yes', 'fail_node': 'no', 'partial_node': 'hm',
         'script': "tw.vars.set('won', True)", 'fail_script': "tw.vars.set('lost', True)",
         'check': {'stat': 'charisma'}}]},
    'yes': {'npc_text': 'Fine.', 'responses': ['Thanks.']},
    'hm': {'npc_text': 'Hm. Fine.', 'responses': ['Thanks.']},
    'no': {'npc_text': 'Get lost.', 'responses': ['Bye.']},
}}, on_end='talk_ended', speaker='Brom')
"""


async def _manager(db, code: str = OPEN_GATE) -> GameTurnManager:
    user, adv, _avatar, _state = await _seed_game_context(db)
    adv.original_manifest = {"init_script": INIT_SCRIPT}
    await db.commit()
    manager = GameTurnManager(db, "session-1", user)
    await manager.initialize()
    manager.avatar.stamina = 50
    await _open(manager, code)
    return manager


async def _open(manager, code: str = OPEN_GATE) -> None:
    await manager._execute_inline_script(code, "on_interact", "BROM")
    await manager.db.commit()


async def _answer(manager, index: int, die: int | None = None) -> dict:
    if die:
        force_next_die(manager.state, die)
    dialog = pending_dialog(manager.state.entity_states)
    return await DialogChoiceResolver(manager).resolve(dialog["id"], index, None)


def _view(manager) -> dict:
    view = open_dialog_view(manager.adventure, manager.state, manager.avatar)
    assert view is not None
    return view


def _var(manager, name: str):
    return manager.state.entity_states.get("__script_vars__", {}).get(name)


async def test_the_player_sees_the_odds_before_choosing(setup_test_db):
    async with TestSessionLocal() as db:
        manager = await _manager(db)

        first, _second, last = _view(manager)["options"]
        # Charisma 10 against 20, the papers are not carried, the boots hinder.
        assert (first["check"]["chance"], first["check"]["bonus"]) == (45, -2)
        assert [b["label"] for b in first["check"]["bonuses"]] == ["Muddy boots"]
        assert first["locked"] is False
        assert "check" not in last


async def test_the_handler_gets_the_result_and_the_story_shows_the_roll(setup_test_db):
    async with TestSessionLocal() as db:
        manager = await _manager(db)

        result = await _answer(manager, 0, die=20)

        assert result["check"]["critical"] is True
        assert _var(manager, "answer") == "critical"
        rows = (await db.execute(select(ChatMessage.role, ChatMessage.content))).all()
        contents = [content for _role, content in rows]
        rolled = next(i for i, c in enumerate(contents) if "CHARISMA CHECK" in c)
        assert contents[rolled - 1].startswith("[Choice]")
        assert CHECKS_KEY not in manager.state.entity_states


async def test_answers_without_a_check_roll_nothing(setup_test_db):
    async with TestSessionLocal() as db:
        manager = await _manager(db)
        result = await _answer(manager, 2)
        assert result["check"] is None and _var(manager, "answer") == "none"


async def test_a_narrow_success_has_a_price(setup_test_db):
    async with TestSessionLocal() as db:
        manager = await _manager(db)
        result = await _answer(manager, 1, die=4)
        assert result["check"]["partial"] and result["check"]["success"]
        assert manager.avatar.stamina == 40


async def test_a_failed_answer_is_locked_until_something_changed(setup_test_db):
    async with TestSessionLocal() as db:
        manager = await _manager(db)
        await _answer(manager, 0, die=2)
        assert _var(manager, "answer") == "failure"

        await _open(manager)
        assert [o.get("locked") for o in _view(manager)["options"]] == [True, False, None]
        with pytest.raises(HTTPException) as error:
            await _answer(manager, 0)
        assert error.value.status_code == 409
        text = _options_text(
            answerable_dialog(manager, pending_dialog(manager.state.entity_states))
        )
        assert "delivery" not in text and "risky: 75% chance" in text

        manager.avatar.inventory = [{"id": "PASS", "name": "Forged papers"}]
        assert _view(manager)["options"][0]["locked"] is False


async def test_the_last_way_out_is_never_locked(setup_test_db):
    code = (
        "tw.dialog.choose('Open?', [{'label': 'Push', 'check': {'stat': 'STR'}}], "
        "on_choice='gate_answer')"
    )
    async with TestSessionLocal() as db:
        manager = await _manager(db, code)
        await _answer(manager, 0, die=2)
        await _open(manager, code)
        assert _view(manager)["options"][0]["locked"] is False


@pytest.mark.parametrize(
    ("die", "npc_line", "won", "lost"),
    [(15, "Fine.", True, None), (8, "Hm. Fine.", True, None), (2, "Get lost.", None, True)],
)
async def test_a_tree_branches_on_the_result(setup_test_db, die, npc_line, won, lost):
    async with TestSessionLocal() as db:
        manager = await _manager(db, OPEN_TREE)
        await _answer(manager, 0, die=die)
        assert pending_dialog(manager.state.entity_states)["prompt"] == npc_line
        assert (_var(manager, "won"), _var(manager, "lost")) == (won, lost)


def test_a_tree_reports_unknown_check_nodes():
    tree = {"nodes": {"a": {"npc_text": "x", "responses": [
        {"text": "y", "check": {"stat": "wisdom"}, "fail_node": "nowhere"}]}}}  # fmt: skip
    assert "nowhere" in normalize_tree(tree)[1]


def _run(code: str, context: GameContext) -> None:
    ScriptRunner([]).execute_code(code, {"tw": context, "game": context})


def test_scripts_roll_visible_checks():
    context = GameContext(checks={"attributes": {"dexterity": 14}, "forced": 15})
    _run(
        "r = tw.checks.roll('dexterity', 'hard', reason='Pick the lock')\n"
        "tw.vars.set('ok', r['success'])\n"
        "tw.vars.set('chance', tw.checks.chance('dexterity', 'medium'))",
        context,
    )
    assert context.changeset.var_updates == {"ok": True, "chance": 75}
    assert "**DEXTERITY CHECK** (hard · 55%): Pick the lock" in context.changeset.system_messages[0]


async def test_a_script_roll_uses_up_the_forced_die(setup_test_db):
    async with TestSessionLocal() as db:
        manager = await _manager(db, "pass")
        force_next_die(manager.state, 17)
        await _open(manager, "tw.vars.set('die', tw.checks.roll('wisdom')['roll'])")
        assert _var(manager, "die") == 17
        assert CHECKS_KEY not in manager.state.entity_states
