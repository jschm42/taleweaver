"""NPC attitude: the scale, the reaction roll, checks, prompts and scripts."""

from types import SimpleNamespace

import pytest

from backend.engine.attitudes import reaction
from backend.engine.attitudes.core import (
    ATTITUDES_KEY,
    apply_attitude_ops,
    attitude_of,
    authored_attitude,
    mark_attitudes,
    seed_attitudes,
    store_attitude,
    strain_attitude,
)
from backend.engine.attitudes.prompt import attitude_prompt_block
from backend.engine.blueprint import analyze_blueprint
from backend.engine.checks.dialog_checks import DialogChecks
from backend.engine.manifest_apply.npcs import npc_metadata
from backend.engine.scripting.context import GameContext
from backend.engine.world.world_schemas import WorldNPCSchema
from backend.models.avatar import Avatar


def _npc(npc_id="BROM", name="Brom", **metadata):
    return SimpleNamespace(id=npc_id, name=name, entity_type="NPC", metadata_json=metadata)


def _states(value=0, **fields):
    return {ATTITUDES_KEY: {"BROM": {"name": "Brom", "value": value, **fields}}}


@pytest.mark.parametrize(
    ("raw", "value"),
    [("wary", -1), ("HOSTILE", -2), (5, 2), ("1", 1), (0, 0), (None, None), ("odd", None), (True, None)],
)  # fmt: skip
def test_start_values_accept_words_and_numbers(raw, value):
    assert authored_attitude({"attitude": raw}) == value


def test_seeding_keeps_what_the_session_changed():
    states = _states(2)

    added = seed_attitudes(states, [_npc(attitude=-1), _npc("EDDA", "Edda", attitude=1), _npc("X")])

    assert added and attitude_of(states, "brom") == 2 and attitude_of(states, "EDDA") == 1
    assert attitude_of(states, "X") is None
    assert not seed_attitudes(states, [_npc(attitude=-1)])


@pytest.mark.parametrize(
    ("dice", "attitude", "kind", "label", "change"),
    [
        ((1, 1), 0, "meeting", "openly hostile", -1),
        ((3, 3), 0, "provocation", "dismissive", 0),
        ((3, 4), 0, "meeting", "matter-of-fact", 0),
        ((3, 4), 2, "meeting", "forthcoming", 0),
        ((4, 5), 0, "favour", "helpful", 1),
    ],
)
def test_reaction_table(monkeypatch, dice, attitude, kind, label, change):
    rolls = iter(dice)
    monkeypatch.setattr(reaction.random, "randint", lambda *_a: next(rolls))

    result = reaction.roll_reaction(attitude, kind)

    assert (result.label, result.change) == (label, change)


def test_the_prompt_names_only_present_npcs_with_an_attitude():
    states = {**_states(-1), "GONE": {"is_hidden": True}}
    present = [_npc(), _npc("NOBODY", "Nobody")]

    mechanics = attitude_prompt_block(states, present, for_mechanics=True)
    narration = attitude_prompt_block(states, present, for_mechanics=False)

    assert "Brom (BROM): wary" in mechanics and "npc_reactions" in mechanics
    assert "Brom: wary" in narration and "npc_reactions" not in narration
    assert "Nobody" not in mechanics
    assert attitude_prompt_block(states, [_npc("NOBODY")], for_mechanics=True) == ""


def test_the_card_carries_the_attitude():
    cards = [{"id": "BROM"}, {"id": "X"}]

    mark_attitudes(cards, _states(1))

    assert cards == [{"id": "BROM", "attitude": {"value": 1, "label": "friendly"}}, {"id": "X"}]


def _dialog(**check):
    check = {"stat": "charisma", "difficulty": "medium", "bonuses": [], **check}
    option = {"index": 0, "label": "Please.", "check": check}
    return {"speaker": "Brom", "prompt": "No.", "options": [option]}


def _checks(states):
    state = SimpleNamespace(entity_states=states, current_scene_id="INN", active_sequence_id=None)
    avatar = Avatar(
        **dict.fromkeys(("strength", "dexterity", "intelligence", "wisdom", "charisma"), 10),
        inventory=[],
        status_effects=[],
    )
    return state, DialogChecks(SimpleNamespace(), state, avatar)


@pytest.mark.parametrize(("attitude", "chance"), [(-2, 35), (0, 55), (2, 75)])
def test_the_speakers_attitude_moves_the_chance(attitude, chance):
    dialog = _dialog()
    _state, checks = _checks(_states(attitude))

    assert checks.odds(dialog, dialog["options"][0]["check"]).chance == chance


def test_a_narrow_success_strains_the_attitude_down_to_hostile():
    state, _ = _checks(_states(-1))

    assert "hostile" in strain_attitude(state, "BROM")
    assert strain_attitude(state, "BROM") == ""
    assert strain_attitude(state, "STRANGER") == ""


def _context(states, charisma=10):
    npc = {"id": "BROM", "name": "Brom", "entity_type": "NPC", "metadata_json": {}}
    return GameContext(
        avatar_data={"charisma": charisma},
        entities={"BROM": npc},
        attitudes=states.get(ATTITUDES_KEY),
    )


def test_scripts_read_and_change_the_attitude():
    states = _states(0)
    ctx = _context(states)
    brom = ctx.npcs.get("BROM")

    assert brom.change_attitude(-1, reason="the broken mug") == -1
    assert brom.attitude_label == "wary"
    brom.attitude = 9
    assert brom.attitude == 2

    assert "wary towards you (was neutral) (the broken mug)" in ctx.changeset.system_messages[0]
    assert ctx.changeset.has_changes
    assert attitude_of(states, "BROM") == 0  # nothing is stored before the changeset applies
    apply_attitude_ops(states, ctx.changeset.attitude_ops)
    assert attitude_of(states, "BROM") == 2


def test_a_scripted_reaction_counts_the_first_impression(monkeypatch):
    monkeypatch.setattr(reaction.random, "randint", lambda *_a: 5)
    ctx = _context(_states(0), charisma=16)

    result = ctx.npcs.get("BROM").react(reason="a loud entrance")

    assert result == {"reaction": "helpful", "total": 11, "change": 1, "attitude": 1}
    assert "a loud entrance" in ctx.changeset.gm_directions[0]
    assert any("[2d6]" in m for m in ctx.changeset.system_messages)


def test_the_start_attitude_survives_blueprint_schema_and_manifest():
    text = "[Scene: GATE] Gate\nWindy.\n[NPC: BROM] Brom\nin: GATE\nattitude: Wary\n"
    blueprint, issues = analyze_blueprint(text)
    npc = next(b for b in blueprint.blocks if b.kind == "npc")
    assert issues == [] and npc.fields["attitude"].value == "wary"
    assert "attitude" in WorldNPCSchema.model_fields

    metadata = npc_metadata({"id": "BROM", "attitude": "wary"})
    assert metadata["attitude"] == -1
    assert npc_metadata({"id": "BROM", "metadata_json": metadata})["attitude"] == -1
    assert npc_metadata({"id": "RAT"})["attitude"] is None


def test_the_editor_stores_and_removes_the_start_attitude():
    metadata = {"attitude": 1, "memory_slots": 2}

    store_attitude(metadata, "hostile")
    assert metadata["attitude"] == -2
    store_attitude(metadata, "")
    assert metadata == {"memory_slots": 2}
