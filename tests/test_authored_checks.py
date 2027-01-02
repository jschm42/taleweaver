"""Checks an author places on characters, objects, scenes and exits."""

import json
from types import SimpleNamespace

import pytest

from backend.api.routes.adventures.editing.ai_fix_patches import _patch_npc_fields
from backend.core.script_validator import check_scripts_and_guards
from backend.core.world_validator import validate_adventure
from backend.engine.adventures.adventure_exporter import AdventureExporter
from backend.engine.agent.agent_logic import build_player_perception_context
from backend.engine.blueprint import analyze_blueprint
from backend.engine.blueprint.merge import apply_blueprint
from backend.engine.checks.authored import (
    checks_in_reach,
    find_check,
    normalize_checks,
    store_authored_checks,
)
from backend.engine.checks.state import solved_checks
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.world.exit_fields import EXIT_CONTENT_FIELDS
from backend.engine.world.scene_fields import scene_content, scene_content_from_dict
from backend.engine.world.world_check_schema import AuthoredCheckSchema
from backend.engine.world.world_manifest_applier import apply_manifest
from backend.engine.world.world_object_schema import WorldObjectSchema
from backend.engine.world.world_schemas import WorldExitSchema, WorldNPCSchema, WorldSceneSchema
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldEntity, WorldExit, WorldScene
from tests.conftest import TestSessionLocal
from tests.test_check_turn import _turn
from tests.test_combat_encounters import SESSION_ID, _seed
from tests.test_npc_reaction_turn import game as reaction_game

# What Pass 1 answers and the prompts of both passes.
game = reaction_game

PASSAGE = {
    "id": "passage",
    "attempt": "Get Brom to talk about the passage",
    "difficulty": "hard",
    "secret": "The passage is behind the altar.",
    "outcomes": {"fumble": "Brom calls the guards.", "odd": "x"},
    "on_success_script": "tw.vars.set('told', check['grade'])",
    "on_failure_script": "tw.vars.set('told', 'no')",
}
ASKED = [{"stat": "strength", "difficulty": "easy", "reason": "x", "check_id": "BROM.PASSAGE"}]


def test_an_authored_check_is_normalized():
    (check,) = normalize_checks([PASSAGE, {"attempt": " "}, "junk", PASSAGE])
    assert (check["id"], check["stat"], check["difficulty"]) == ("PASSAGE", "charisma", "hard")
    assert check["outcomes"] == {"fumble": "Brom calls the guards."}
    assert normalize_checks([]) is None and normalize_checks("x") is None
    assert normalize_checks([check]) == [check]


def test_an_empty_list_removes_the_checks():
    metadata = {"checks": normalize_checks([PASSAGE]), "red_lines": ["Leaves his post"]}
    store_authored_checks(metadata, {"checks": None})
    assert set(metadata) == {"checks", "red_lines"}
    store_authored_checks(metadata, {"checks": [], "red_lines": [" "]})
    assert metadata == {}


def test_a_check_is_found_by_its_key_or_unique_id():
    scene = WorldScene(id="CRYPT", label="Crypt", checks=[{"id": "A", "attempt": "Read it"}])
    way = WorldExit(
        from_scene_id="CRYPT",
        to_scene_id="HALL",
        label="Gap",
        checks=[{"id": "A", "attempt": "Jump"}],
    )
    npc = WorldEntity(
        id="BROM", name="Brom", entity_type="NPC", metadata_json={"checks": [PASSAGE]}
    )
    placed = checks_in_reach(scene, [way], [npc])
    assert [p.key for p in placed] == ["CRYPT.A", "CRYPT_TO_HALL.A", "BROM.PASSAGE"]
    assert find_check(placed, "passage").npc_id == "BROM"
    assert find_check(placed, "crypt_to_hall.a").owner_name == "Gap"
    assert find_check(placed, "A") is None and find_check(placed, None) is None


def test_copies_and_patches_keep_the_checks():
    checks = normalize_checks([PASSAGE])
    scene = WorldScene(id="CRYPT", label="Crypt", description="", checks=checks)
    assert scene_content(scene)["checks"] == checks
    assert scene_content_from_dict({"id": "CRYPT", "checks": [PASSAGE]})["checks"] == checks
    assert "checks" in EXIT_CONTENT_FIELDS
    npc = WorldEntity(id="BROM", entity_type="NPC", metadata_json={"attitude": 1})
    _patch_npc_fields(npc, {"checks": [PASSAGE], "red_lines": ["Betrays the king"]})
    assert npc.metadata_json == {"attitude": 1, "checks": checks, "red_lines": ["Betrays the king"]}


def test_the_validator_reads_scripts_and_conditions_of_checks():
    broken = {**PASSAGE, "on_success_script": "if:", "guard_expression": "1 +"}
    adventure = {
        "scenes": [{"id": "CRYPT", "checks": [broken]}],
        "npcs": [{"id": "BROM", "metadata_json": {"checks": [PASSAGE]}}],
    }
    found = [(f.code, f.location) for f in check_scripts_and_guards(adventure)]
    assert ("script_syntax_error", "scene:CRYPT") in found
    assert ("guard_syntax_error", "scene:CRYPT") in found
    assert not [f for f in found if f[1] == "entity:BROM"]


def test_the_blueprint_line_becomes_a_check():
    line = (
        "check: Talk Brom into opening the gate | str very hard | id: gate | retry | "
        "bonus: The letter = 2 if tw.player.has_item('LETTER') | secret: It squeaks. | "
        "narrow: He wants gold. | on_success: tw.flags.set('open', True)"
    )
    text = (
        f"[Scene: GATE] Gate\n{line}\nBig.\n[Scene: YARD] Yard\nWide.\n"
        f"[NPC: BROM] Brom\nin: GATE\n{line}\nred_line: Leaves his post\nA dwarf.\n"
        f"[Item: DIAL] Dial\nin: GATE\n{line}\nOld.\n[Exit: GATE -> YARD] a gap\n{line}\n"
    )
    blueprint, _ = analyze_blueprint(text)
    manifest: dict = {
        "scenes": [{"id": "GATE"}, {"id": "YARD"}], "exits": [],
        "npcs": [{"id": "BROM"}], "objects": [{"id": "DIAL"}],
    }  # fmt: skip
    apply_blueprint(manifest, blueprint)

    assert blueprint.issues == []
    npc = manifest["npcs"][0]
    (check,) = npc["checks"]
    assert (check["id"], check["stat"], check["difficulty"]) == ("GATE", "strength", "very_hard")
    guard = "tw.player.has_item('LETTER')"
    assert check["bonuses"] == [{"label": "The letter", "value": 2, "if": guard}]
    assert check["outcomes"] == {"narrow": "He wants gold."} and check["retry"] is True
    assert npc["red_lines"] == ["Leaves his post"]
    for owner in (manifest["scenes"][0], manifest["objects"][0], manifest["exits"][0]):
        assert owner["checks"] == [check]

    bad, _ = analyze_blueprint(text.replace("very hard", "impossible"))
    assert any("impossible" in issue.message for issue in bad.issues)


def test_the_generation_schema_reaches_the_stored_check():
    for schema in (WorldSceneSchema, WorldExitSchema, WorldNPCSchema, WorldObjectSchema):
        assert "checks" in schema.model_fields
    bonus = {"label": "Letter", "value": 2, "condition": "True"}
    raw = AuthoredCheckSchema(
        id="gate", attempt="Open it", bonuses=[bonus], outcomes={"failure": "It hurts."}
    ).model_dump()
    (check,) = normalize_checks([raw])
    assert check["bonuses"] == [{"label": "Letter", "value": 2, "if": "True"}]
    assert check["outcomes"] == {"failure": "It hurts."}


@pytest.mark.asyncio
async def test_import_and_export_keep_the_checks(setup_test_db):
    checks = normalize_checks([PASSAGE])
    place = {"description": "Old.", "image_url": "https://img/x.webp", "checks": [PASSAGE]}
    manifest = {
        "adventure": {"title": "T"},
        "protagonist": {"name": "Hero"},
        "scenes": [
            {"id": "A", "name": "A", **place},
            {"id": "B", "name": "B", "description": "", "image_url": "https://img/x.webp"},
        ],
        "npcs": [
            {"id": "BROM", "name": "Brom", "current_scene_id": "A", "red_lines": ["No"], **place}
        ],
        "objects": [{"id": "DIAL", "name": "Dial", "current_scene_id": "A", **place}],
        "exits": [{"from_scene_id": "A", "to_scene_id": "B", "label": "gap", "checks": [PASSAGE]}],
    }
    async with TestSessionLocal() as db:
        db.add(AdventureTemplate(id="t1", title="T", original_prompt="p"))
        await db.commit()
        await apply_manifest(db, "t1", manifest)
        exported = await AdventureExporter.build_full_manifest(db, "t1")
    (npc,), (dial,) = exported["npcs"], exported["objects"]
    scene = next(s for s in exported["scenes"] if s["id"] == "A")
    assert [o["checks"] for o in (scene, exported["exits"][0])] == [checks, checks]
    assert [(o.get("metadata_json") or o)["checks"] for o in (npc, dial)] == [checks, checks]
    assert (npc.get("metadata_json") or npc)["red_lines"] == ["No"]


def _warnings(check, mode="rpg", **adventure):
    npc = {"id": "BROM", "name": "Brom", "entity_type": "NPC", "metadata_json": {"checks": [check]}}
    payload = {"adventure": {"rule_enforcement_mode": mode, **adventure}, "npcs": [npc]}
    codes = {"checks_need_rpg", "check_without_consequence", "check_blocks_main_path"}
    return {f.code for f in validate_adventure(payload)} & codes


def test_the_validator_warns_about_checks_that_do_not_hold_up():
    check = {"attempt": "Ask", "on_success_script": "tw.flags.set('known', True)"}
    chapter = {"sequences": [{"id": "A", "guard_expression": "tw.flags.get('known') == True"}]}
    assert _warnings(check) == set()
    assert _warnings(check, mode="story") == {"checks_need_rpg"}
    assert _warnings({**check, "retry": True}) == {"check_without_consequence"}
    assert _warnings({**check, "retry": True, "outcomes": {"failure": "Pain"}}) == set()
    assert _warnings(check, **chapter) == {"check_blocks_main_path"}
    other_way = {"scripts": [{"id": "S", "code": 'tw.flags.set("known", True)'}]}
    assert _warnings(check, **chapter, **other_way) == set()


def test_the_play_agent_sees_the_attitude():
    npc = WorldEntity(id="BROM", name="Brom", description="A dwarf.", entity_type="NPC")
    state = SimpleNamespace(
        current_scene_id=None, entity_states={"__attitudes__": {"BROM": {"value": -1}}}
    )
    text = build_player_perception_context(
        SimpleNamespace(title="T", description=""), state, SimpleNamespace(entities=[npc])
    )
    assert "Brom (wary towards you): A dwarf." in text


async def _session(db, check=None, **metadata):
    user, *_ = await _seed(db)
    metadata = {"checks": [check or PASSAGE], "on_interact_text": "Hm?", **metadata}
    db.add(
        WorldEntity(
            id="BROM", session_id=SESSION_ID, name="Brom", description="A dwarf.",
            entity_type="NPC", current_scene_id="ARENA", is_attackable=False,
            metadata_json=metadata,
        )
    )  # fmt: skip
    await db.commit()
    return user


@pytest.mark.asyncio
async def test_a_success_reveals_the_secret_once(setup_test_db, game):
    async with TestSessionLocal() as db:
        user = await _session(db, red_lines=["Leaves his post"])
        game.event = {"requested_skill_checks": ASKED}
        manager, stream = await _turn(db, user, die=20, message="Brom, where is the passage?")

        assert "BROM.PASSAGE (Brom): Get Brom to talk" in game.mechanics[-1]
        assert "Brom: Leaves his post" in game.mechanics[-1]
        assert "behind the altar" not in game.mechanics[-1]
        # The author's attribute and level count, not those of Pass 1.
        assert "CHARISMA CHECK" in stream and "24" in stream
        assert "behind the altar" in game.narration[-1]
        assert solved_checks(manager.state.entity_states) == ["BROM.PASSAGE"]
        client = await AdventureLogic.build_session_entities(db, manager.state)
        assert "Brom" in str(client) and "altar" not in str(client)
        assert '"told": "critical"' in json.dumps(manager.state.entity_states)

        _manager, stream = await _turn(db, user, die=2, message="Brom, the passage again?")
        assert "CHARISMA CHECK" not in stream
        assert "ALREADY REVEALED" in game.mechanics[-1]
        assert "BROM.PASSAGE" not in game.mechanics[-1]


@pytest.mark.asyncio
async def test_a_fumble_keeps_the_secret(setup_test_db, game):
    async with TestSessionLocal() as db:
        user = await _session(db)
        game.event = {"requested_skill_checks": ASKED}
        manager, _stream = await _turn(db, user, die=1, message="Brom, where is the passage?")
        assert "behind the altar" not in game.narration[-1]
        assert "Brom calls the guards." in game.narration[-1]
        assert solved_checks(manager.state.entity_states) == []
        assert "passage" in game.mechanics[-1]


@pytest.mark.asyncio
async def test_an_unmet_condition_hides_the_check(setup_test_db, game):
    async with TestSessionLocal() as db:
        guard = "tw.vars.get('trusted') == True"
        user = await _session(db, check={**PASSAGE, "guard_expression": guard})
        manager, _stream = await _turn(db, user, message="Brom, where is the passage?")
        assert "AUTHORED CHECKS" not in game.mechanics[-1]
        assert manager.open_checks == []


@pytest.mark.asyncio
@pytest.mark.parametrize(("check_id", "rolled"), [("BROM.PASSAGE", True), (None, False)])
async def test_with_the_module_off_only_authored_checks_roll(setup_test_db, game, check_id, rolled):
    async with TestSessionLocal() as db:
        user = await _session(db)
        adventure = await db.get(AdventureTemplate, "adv-enc")
        adventure.features = {"checks": "off"}
        await db.commit()
        game.event = {"requested_skill_checks": [{**ASKED[0], "check_id": check_id}]}
        _manager, stream = await _turn(db, user, die=15, message="Brom, the passage?")
        assert ("CHECK" in stream) is rolled


PICK = {
    "id": "pick",
    "attempt": "Pick the lock without the key",
    "stat": "dexterity",
    "on_success_script": "tw.exits.unlock('ARENA', 'VAULT')",
}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("die", "script", "violation"),
    [(20, PICK["on_success_script"], False), (20, "", True), (2, PICK["on_success_script"], False)],
)
async def test_the_script_of_a_solved_check_decides_the_lock(
    setup_test_db, game, die, script, violation
):
    """Pass 1 also reports the unlock and the move; the missing key is then no failure."""
    async with TestSessionLocal() as db:
        user, *_ = await _seed(db)
        db.add(WorldScene(id="VAULT", session_id=SESSION_ID, label="Vault", description="Dark."))
        db.add(
            WorldExit(
                id="EXIT_VAULT", session_id=SESSION_ID, from_scene_id="ARENA", to_scene_id="VAULT",
                label="an iron door", exit_type="bidirectional", is_locked=True,
                item_to_unlock="VAULT_KEY", checks=[{**PICK, "on_success_script": script}],
            )
        )  # fmt: skip
        await db.commit()
        game.event = {
            "requested_skill_checks": [
                {"stat": "dexterity", "reason": "x", "check_id": "ARENA_TO_VAULT.PICK"}
            ],
            "updated_exits": [
                {"from_scene_id": "ARENA", "to_scene_id": "VAULT", "is_locked": False}
            ],
            "new_scene_id": "VAULT",
        }
        manager, stream = await _turn(db, user, die=die, message="I pick the lock.")
        opened = die == 20 and bool(script)
        assert ("specific item" in stream + game.narration[-1]) is violation
        assert manager.state.current_scene_id == "ARENA"
        way = await db.get(WorldExit, "EXIT_VAULT")
        await db.refresh(way)
        assert way.is_locked is not opened


@pytest.mark.asyncio
async def test_the_script_of_a_solved_check_decides_a_container(setup_test_db, game):
    async with TestSessionLocal() as db:
        user, *_ = await _seed(db)
        db.add(
            WorldEntity(
                id="SAFE", session_id=SESSION_ID, name="Safe", description="Steel.",
                entity_type="OBJECT", current_scene_id="ARENA",
                metadata_json={
                    "type": "CONTAINER", "locked": True, "item_to_unlock": "SAFE_KEY",
                    "checks": [{**PICK, "on_success_script": "tw.objects.unlock('SAFE')"}],
                },
            )
        )  # fmt: skip
        await db.commit()
        game.event = {
            "requested_skill_checks": [
                {"stat": "dexterity", "reason": "x", "check_id": "SAFE.PICK"}
            ],
            "updated_entities": [{"entity_id": "SAFE", "locked": False}],
        }
        manager, stream = await _turn(db, user, die=20, message="I pick the lock of the safe.")
        assert "specific item" not in stream + game.narration[-1]
        assert (manager.state.entity_states.get("SAFE") or {}).get("locked") is False
