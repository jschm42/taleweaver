"""NPC reactions inside a real turn: first meeting, provocation and checks on an NPC."""

from types import SimpleNamespace

import pytest

from backend.core.llm_router import GameMasterLLM
from backend.engine.attitudes import reaction
from backend.engine.attitudes.core import attitude_entry, attitude_of
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity
from tests.conftest import TestSessionLocal
from tests.test_check_turn import _turn
from tests.test_combat_encounters import SESSION_ID, _seed

pytestmark = pytest.mark.asyncio


@pytest.fixture
def game(monkeypatch):
    """What Pass 1 answers (``event``), the 2d6 (``dice``) and the prompts of both passes."""
    game = SimpleNamespace(event={}, dice=[3, 4], mechanics=[], narration=[])

    async def complex_task(_llm, *args, response_model=None, **kwargs):
        if "narrative_description" not in response_model.model_fields:
            return response_model()
        game.mechanics.append(str(args) + str(kwargs))
        return response_model(narrative_description="You talk.", **game.event)

    async def simple_task(_llm, *_args, **_kwargs):
        return "ok"

    async def stream(_llm, *args, **kwargs):
        game.narration.append(str(args) + str(kwargs))

        async def chunks():
            delta = SimpleNamespace(content="Hm.")
            yield SimpleNamespace(choices=[SimpleNamespace(delta=delta, finish_reason=None)])

        return chunks()

    def die(low, high):
        return game.dice.pop(0) if high == 6 and game.dice else low

    monkeypatch.setattr(GameMasterLLM, "_get_decrypted_key", lambda *_a: "dummy")
    monkeypatch.setattr(GameMasterLLM, "aexecute_complex_task", complex_task)
    monkeypatch.setattr(GameMasterLLM, "aexecute_simple_task", simple_task)
    monkeypatch.setattr(GameMasterLLM, "stream_simple_task", stream)
    monkeypatch.setattr(reaction, "random", SimpleNamespace(randint=die))
    return game


async def _session(db, attitude=0, **metadata):
    user, *_ = await _seed(db)
    db.add(
        WorldEntity(
            id="BROM", session_id=SESSION_ID, name="Brom", description="A dwarf.",
            entity_type="NPC", current_scene_id="ARENA", is_attackable=False,
            metadata_json={"attitude": attitude, **metadata},
        )
    )  # fmt: skip
    await db.commit()
    return user


def _attitude(manager):
    return attitude_of(manager.state.entity_states, "BROM")


async def test_the_first_meeting_is_rolled_once(setup_test_db, game):
    async with TestSessionLocal() as db:
        user = await _session(db)
        game.dice = [1, 1]
        manager, stream = await _turn(db, user, message="I greet Brom")

        assert "reacts: openly hostile" in stream and "[2d6] 1 + 1" in stream
        assert _attitude(manager) == -1
        assert "openly hostile" in game.narration[-1]
        assert "Brom (BROM): neutral" in game.mechanics[-1]

        _manager, stream = await _turn(db, user, message="I greet Brom")
        assert "reacts" not in stream
        assert "Brom (BROM): wary" in game.mechanics[-1]


async def test_a_scripted_greeting_is_not_rolled(setup_test_db, game):
    async with TestSessionLocal() as db:
        user = await _session(db, on_interact_text="Brom nods.")
        manager, stream = await _turn(db, user, message="I greet Brom")

        assert "reacts" not in stream
        assert attitude_entry(manager.state.entity_states, "BROM")["met"] is True


async def test_a_provocation_counts_once_per_visit(setup_test_db, game):
    async with TestSessionLocal() as db:
        user = await _session(db)
        report = {"npc_id": "BROM", "kind": "provocation", "reason": "spat in the beer"}
        game.event = {"npc_reactions": [report, report]}
        game.dice = [2, 3, 1, 1]
        manager, stream = await _turn(db, user, message="I spit into the beer of Brom")

        assert stream.count("reacts:") == 1 and "spat in the beer" in game.narration[-1]
        assert _attitude(manager) == -1

        manager, stream = await _turn(db, user, message="Again!")
        assert "reacts:" not in stream and _attitude(manager) == -1


async def test_a_check_on_the_npc_uses_the_attitude_and_replaces_the_reaction(setup_test_db, game):
    async with TestSessionLocal() as db:
        user = await _session(db, attitude=1)
        check = {"stat": "charisma", "difficulty": "medium", "reason": "Talk", "npc_id": "Brom"}
        game.event = {"requested_skill_checks": [check]}
        # charisma 10 + friendly 2 + 6 = 18: missed by 2
        manager, stream = await _turn(db, user, die=6, message="I ask Brom for his key")

        assert "Brom is friendly +2" in stream and "NARROW SUCCESS" in stream
        assert "reacts:" not in stream
        assert _attitude(manager) == 0


async def test_story_adventures_and_a_switched_off_module_have_no_attitudes(setup_test_db, game):
    async with TestSessionLocal() as db:
        user = await _session(db)
        template = (await db.execute(AdventureTemplate.__table__.select())).first()
        row = await db.get(AdventureTemplate, template.id)
        row.features = {"npc_attitude": "off"}
        await db.commit()
        manager, stream = await _turn(db, user, message="I greet Brom")

        assert "reacts" not in stream and _attitude(manager) is None
        assert "NPC ATTITUDE" not in game.mechanics[-1]
