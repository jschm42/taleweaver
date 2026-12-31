"""A dice check inside a real turn: the die decides what of Pass 1's answer happens."""

from types import SimpleNamespace

import pytest

from backend.core import prompts
from backend.core.llm_router import GameMasterLLM
from backend.engine.debug_commands.debug_engine import DebugEngine
from backend.engine.features.rules import compose_mechanics_suffix
from backend.engine.features.settings import disabled_pass1_fields
from backend.engine.interaction.llm_intents import mechanics_intent_for
from backend.engine.turn.turn_manager import GameTurnManager
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity
from tests.test_combat_encounters import SESSION_ID, _seed

pytestmark = pytest.mark.asyncio

CHECK = {"stat": "dexterity", "difficulty": "medium", "reason": "Open it", "affects": ["CHEST"]}


@pytest.fixture
def pass1(monkeypatch):
    """Pass 1 always answers "the chest opens"; ``prompts`` collects what Pass 2 gets."""
    answer = SimpleNamespace(prompts=[], discovery_calls=0, check=dict(CHECK))

    async def complex_task(_llm, *_args, response_model=None, **_kwargs):
        if "narrative_description" not in response_model.model_fields:
            answer.discovery_calls += response_model.__name__ == "DiscoveryCheckResponse"
            return response_model()
        return response_model(
            narrative_description="The chest springs open.",
            updated_entities=[{"entity_id": "CHEST", "name": "Open chest"}],
            requested_skill_checks=[answer.check, {**answer.check, "stat": "wisdom"}],
        )

    async def simple_task(_llm, *_args, **_kwargs):
        return "ok"

    async def stream(_llm, *args, **kwargs):
        answer.prompts.append(str(args) + str(kwargs))

        async def chunks():
            delta = SimpleNamespace(content="Dust.")
            yield SimpleNamespace(choices=[SimpleNamespace(delta=delta, finish_reason=None)])

        return chunks()

    monkeypatch.setattr(GameMasterLLM, "_get_decrypted_key", lambda *_a: "dummy")
    monkeypatch.setattr(GameMasterLLM, "aexecute_complex_task", complex_task)
    monkeypatch.setattr(GameMasterLLM, "aexecute_simple_task", simple_task)
    monkeypatch.setattr(GameMasterLLM, "stream_simple_task", stream)
    return answer


async def _session(db, **chest):
    user, avatar, state = await _seed(db)
    db.add(
        WorldEntity(
            id="CHEST", session_id=SESSION_ID, name="Chest", description="Old.",
            entity_type="OBJECT", current_scene_id="ARENA", **chest,
        )
    )  # fmt: skip
    await db.commit()
    return user, avatar, state


async def _turn(db, user, die: int | None = None, message: str = "I try to open the chest"):
    manager = GameTurnManager(db, SESSION_ID, user)
    await manager.initialize()
    if die:
        await DebugEngine.handle_debug_command(db, manager.state, f"dice {die}")
        await db.commit()
    chunks = [chunk async for chunk in manager.process_turn(message)]
    return manager, "".join(chunks)


def _chest_name(manager) -> str:
    return str((manager.state.entity_states.get("CHEST") or {}).get("name"))


async def test_a_failed_check_changes_nothing_and_the_narrator_knows(setup_test_db, pass1):
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        user, *_ = await _session(db)
        manager, stream = await _turn(db, user, die=3)

        assert "DEXTERITY CHECK" in stream and "**FAILURE**" in stream
        assert "WISDOM CHECK" not in stream  # one check per message
        assert _chest_name(manager) == "None"
        assert "CHECK RESULT" in pass1.prompts[-1] and "NOT reached" in pass1.prompts[-1]
        assert "springs open" not in pass1.prompts[-1]


async def test_a_success_applies_the_changes(setup_test_db, pass1):
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        user, *_ = await _session(db)
        manager, stream = await _turn(db, user, die=20)

        assert "**CRITICAL SUCCESS**" in stream
        assert _chest_name(manager) == "Open chest"


async def test_a_narrow_success_costs_stamina(setup_test_db, pass1):
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        user, *_ = await _session(db)
        manager, stream = await _turn(db, user, die=8)

        assert "**NARROW SUCCESS**" in stream
        assert _chest_name(manager) == "Open chest"
        assert manager.avatar.stamina == 90


async def test_the_same_attempt_is_not_rolled_again(setup_test_db, pass1):
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        user, *_ = await _session(db)
        await _turn(db, user, die=3)
        manager, stream = await _turn(db, user, die=20, message="I try once more")
        assert "Nothing has changed since the last attempt" in stream
        assert _chest_name(manager) == "None"

        manager.avatar.inventory = [{"id": "CROWBAR", "name": "Crowbar"}]
        await db.commit()
        pass1.check["help_id"] = "crowbar"
        # The forced 20 was not used up by the repeated attempt.
        manager, stream = await _turn(db, user, message="With the crowbar!")
        assert "(Crowbar +2)" in stream and "**CRITICAL SUCCESS**" in stream
        assert _chest_name(manager) == "Open chest"


async def test_a_failed_search_reveals_nothing_later_in_the_turn(setup_test_db, pass1):
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        user, *_ = await _session(db, is_hidden=True, reveal_rule="searching the sand")
        await _turn(db, user, die=3)
        assert pass1.discovery_calls == 0
        await _turn(db, user, die=20, message="I search the other corner")
        assert pass1.discovery_calls == 0  # still the same failed attempt


async def test_story_adventures_keep_their_state_changes(setup_test_db, pass1):
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        user, _avatar, state = await _session(db)
        template = await db.get(AdventureTemplate, state.template_id)
        template.rule_enforcement_mode = "story"
        await db.commit()
        manager, stream = await _turn(db, user, die=3)

        assert "**FAILURE**" in stream
        assert _chest_name(manager) == "Open chest"


async def test_debug_dice_only_takes_a_d20(setup_test_db):
    state = SimpleNamespace(entity_states={})
    for bad in ("dice", "dice 0", "dice 21", "dice x"):
        assert "Usage" in await DebugEngine.handle_debug_command(None, state, bad)
    assert state.entity_states == {}


async def test_the_module_switch_takes_checks_out_of_pass_1():
    flags = {"checks": True}
    assert "requested_skill_checks" not in disabled_pass1_fields(None, flags)
    off = disabled_pass1_fields({"checks": "off"}, flags)
    assert "requested_skill_checks" not in mechanics_intent_for(off).model_fields
    suffix = compose_mechanics_suffix("rpg", disabled={"checks"})
    assert prompts.GM_MECHANICS_CHECK_RULE not in suffix
