"""Tests for Phase 5 MCP status effects, consumable triggers, docs resources, and STATUS_LAB migration."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import select

from backend.core.config import PROJECT_ROOT
from backend.core.mcp_settings import generate_mcp_token
from backend.engine.rules.game_clock import (
    apply_clock_ops,
    get_elapsed_ticks,
    read_clock,
    set_elapsed_ticks,
)
from backend.engine.rules.status_effect_presenter import status_effects_prompt_block
from backend.engine.scripting.context import GameContext
from backend.engine.scripting.runner import ScriptRunner
from backend.engine.sessions.session_adventure import SESSION_MANIFEST_SNAPSHOT_KEY
from backend.engine.turn.consumable_flow import execute_protagonist_consume
from backend.engine.turn.game_clock_flow import run_due_time_events
from backend.engine.world.sections import default_section
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.game_session import GameSession
from backend.models.mcp_token import McpToken
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal
from tests.server_settings_helpers import seed_server_settings


def _rpc(method: str, params: dict | None = None, req_id: int = 1) -> dict:
    payload: dict = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params is not None:
        payload["params"] = params
    return payload


async def _call(client, token: str, name: str, arguments: dict) -> dict:
    res = await client.post(
        "/mcp",
        json=_rpc("tools/call", {"name": name, "arguments": arguments}),
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    return res.json()["result"]


async def _seed_mcp_adventure() -> dict[str, str]:
    plain, prefix, digest = generate_mcp_token()
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db,
            mcp_settings={
                "enabled": True,
                "features": {
                    "read_adventures": True,
                    "read_sessions": True,
                    "edit_adventures": True,
                    "generate_adventures": False,
                    "generate_media": False,
                    "diagnostics": True,
                },
                "allow_destructive": False,
                "allow_cross_user_access": False,
            },
        )
        user = User(username="mcp_status_author", hashed_password="x", role="admin")
        db.add(user)
        await db.flush()
        db.add(
            McpToken(
                name="Status Author Token",
                token_prefix=prefix,
                token_hash=digest,
                user_id=user.id,
            )
        )
        tpl = AdventureTemplate(
            owner_id=user.id,
            title="Test-Lab Status",
            origin_id="test-lab-status",
            version="1.7.0",
            language="en",
            world_sections=[default_section("Test-Lab Status")],
            status_effects=[],
            is_ready=True,
            creation_status="Ready",
        )
        db.add(tpl)
        await db.flush()
        db.add(Avatar(user_id=user.id, template_id=tpl.id, name="Tester", role="QA"))
        db.add(
            WorldScene(
                id="STATUS_LAB",
                template_id=tpl.id,
                label="Status & Conditions Lab",
                description="A stainless medical lab for testing native status effects.",
                section_id="MAIN",
            )
        )
        await db.commit()
        return {"token": plain, "template_id": tpl.id, "user_id": user.id}


async def test_mcp_list_change_set_ops_status_and_consumables(client, setup_test_db):
    seeded = await _seed_mcp_adventure()
    tok = seeded["token"]

    all_ops = (await _call(client, tok, "list_change_set_operations", {}))["structuredContent"][
        "operations"
    ]
    assert "set_status_effect" in all_ops
    assert "delete_status_effect" in all_ops
    assert all_ops["delete_status_effect"]["fields"] == ["effect_id"]

    status_op = (
        await _call(client, tok, "list_change_set_operations", {"op": "set_status_effect"})
    )["structuredContent"]["operations"]["set_status_effect"]
    for field in (
        "id",
        "name",
        "category",
        "duration_ticks",
        "tick_interval_ticks",
        "tick_effects",
    ):
        assert field in status_op["fields"]

    create_fields = set(all_ops["create_entity"]["fields"])
    update_fields = set(all_ops["update"]["fields"])
    consumable_fields = {
        "effects",
        "apply_status_effects",
        "cure_status_effects",
        "cure_categories",
        "cure_tags",
        "on_consume_script",
        "on_consume_text",
    }
    assert consumable_fields <= create_fields
    assert consumable_fields <= update_fields


async def test_mcp_status_effect_change_set_lifecycle_and_validation(client, setup_test_db):
    seeded = await _seed_mcp_adventure()
    tok = seeded["token"]
    tpl_id = seeded["template_id"]

    ops = [
        {
            "op": "set_status_effect",
            "id": "POISONED",
            "name": "Poisoned",
            "category": "poison",
            "tick_interval_ticks": 5,
            "duration_ticks": None,
            "tick_effects": {"hp": -5},
            "cure_tags": ["antidote"],
            "gm_narration_hint": "Green venom burns through their veins.",
        },
        {
            "op": "create_entity",
            "entity_id": "TPL_COND_POISON",
            "entity_type": "OBJECT",
            "item_type": "CONSUMABLE",
            "scene_id": "STATUS_LAB",
            "name": "Vial of Viper Venom",
            "description": "Applies Poisoned.",
            "effects": {"hp": -5},
            "apply_status_effects": [{"effect_id": "POISONED", "stacks": 1, "chance": 1.0}],
            "on_consume_text": "Liquid fire floods your veins!",
        },
        {
            "op": "create_entity",
            "entity_id": "TPL_COND_ANTIDOTE",
            "entity_type": "OBJECT",
            "item_type": "CONSUMABLE",
            "scene_id": "STATUS_LAB",
            "name": "Emerald Antidote",
            "description": "Cures Poisoned.",
            "effects": {"hp": 10},
            "cure_status_effects": ["POISONED"],
            "cure_tags": ["antidote"],
        },
    ]

    # Dry run rolls back
    dry = (
        await _call(
            client, tok, "apply_adventure_changes", {"adventure": tpl_id, "operations": ops}
        )
    )["structuredContent"]
    assert dry["dry_run"] is True
    assert dry["committed"] is False
    assert dry["new_error_count"] == 0

    sec_before = (
        await _call(
            client, tok, "get_adventure_details", {"adventure": tpl_id, "section": "status_effects"}
        )
    )["structuredContent"]
    assert sec_before["status_effects"] == []

    # Commit persists status effect and consumables
    committed = (
        await _call(
            client,
            tok,
            "apply_adventure_changes",
            {"adventure": tpl_id, "operations": ops, "commit": True},
        )
    )["structuredContent"]
    assert committed["committed"] is True

    sec_after = (
        await _call(
            client, tok, "get_adventure_details", {"adventure": tpl_id, "section": "status_effects"}
        )
    )["structuredContent"]
    assert [e["id"] for e in sec_after["status_effects"]] == ["POISONED"]

    summary = (await _call(client, tok, "get_adventure_summary", {"adventure": tpl_id}))[
        "structuredContent"
    ]
    assert summary["status_effects"] == ["POISONED"]

    validated = (await _call(client, tok, "validate_adventure", {"adventure": tpl_id}))[
        "structuredContent"
    ]
    assert validated["error_count"] == 0

    # Invalid interval blocks commit
    bad_interval = (
        await _call(
            client,
            tok,
            "apply_adventure_changes",
            {
                "adventure": tpl_id,
                "commit": True,
                "operations": [
                    {
                        "op": "set_status_effect",
                        "id": "BROKEN",
                        "name": "Broken",
                        "tick_interval_ticks": 0,
                    }
                ],
            },
        )
    )["structuredContent"]
    assert bad_interval["committed"] is False
    assert bad_interval["blocked_by_errors"] is True
    assert any(f["code"] == "status_effect_invalid_interval" for f in bad_interval["new_findings"])

    # Invalid hook script syntax is rejected cleanly
    bad_script = await _call(
        client,
        tok,
        "apply_adventure_changes",
        {
            "adventure": tpl_id,
            "operations": [
                {
                    "op": "set_status_effect",
                    "id": "POISONED",
                    "name": "Poisoned",
                    "on_tick_script": "def _illegal(): pass",
                }
            ],
        },
    )
    assert bad_script["isError"] is True

    # Deleting a referenced status effect introduces dangling reference error and blocks commit
    del_blocked = (
        await _call(
            client,
            tok,
            "apply_adventure_changes",
            {
                "adventure": tpl_id,
                "commit": True,
                "operations": [{"op": "delete_status_effect", "effect_id": "POISONED"}],
            },
        )
    )["structuredContent"]
    assert del_blocked["committed"] is False
    assert del_blocked["blocked_by_errors"] is True
    assert any(f["code"] == "consumable_unknown_status_effect" for f in del_blocked["new_findings"])

    # Clearing references first allows delete_status_effect to commit
    del_ok = (
        await _call(
            client,
            tok,
            "apply_adventure_changes",
            {
                "adventure": tpl_id,
                "commit": True,
                "operations": [
                    {
                        "op": "update",
                        "target_type": "object",
                        "target_id": "TPL_COND_POISON",
                        "apply_status_effects": [],
                    },
                    {
                        "op": "update",
                        "target_type": "object",
                        "target_id": "TPL_COND_ANTIDOTE",
                        "cure_status_effects": [],
                    },
                    {"op": "delete_status_effect", "effect_id": "POISONED"},
                ],
            },
        )
    )["structuredContent"]
    assert del_ok["committed"] is True


async def test_mcp_get_session_state_enriches_status_effects(client, setup_test_db):
    seeded = await _seed_mcp_adventure()
    tok = seeded["token"]
    tpl_id = seeded["template_id"]
    user_id = seeded["user_id"]

    async with TestSessionLocal() as db:
        tpl = await db.get(AdventureTemplate, tpl_id)
        assert tpl is not None
        tpl.status_effects = [
            {
                "id": "POISONED",
                "name": "Poisoned",
                "category": "poison",
                "tick_interval_ticks": 5,
                "duration_ticks": 30,
                "tick_effects": {"hp": -5},
                "gm_narration_hint": "Deadly green toxin.",
            }
        ]
        play_avatar = Avatar(
            user_id=user_id,
            template_id=tpl_id,
            name="Tester",
            role="QA",
            status_effects=[
                {
                    "effect_id": "POISONED",
                    "stacks": 2,
                    "applied_at_tick": 5,
                    "next_tick_at": 15,
                    "expires_at_tick": 35,
                    "ticks_fired": 1,
                    "max_ticks": None,
                    "source_id": "TPL_COND_POISON",
                },
                "Blessed",
            ],
        )
        db.add(play_avatar)
        await db.flush()
        session = GameSession(
            user_id=user_id,
            avatar_id=play_avatar.id,
            template_id=tpl_id,
            adventure_title=tpl.title,
            status="active",
        )
        db.add(session)
        await db.flush()
        db.add(
            SessionState(
                session_id=session.id,
                user_id=user_id,
                template_id=tpl_id,
                avatar_id=play_avatar.id,
                current_scene_id="STATUS_LAB",
                in_game_time=12,
                time_system="relative",
            )
        )
        await db.commit()
        sid = session.id

    res = (await _call(client, tok, "get_session_state", {"session_id": sid}))["structuredContent"]
    assert res["state"]["elapsed_ticks"] == 12
    effects = res["avatar"]["status_effects"]
    assert len(effects) == 2
    poisoned = effects[0]
    assert poisoned["effect_id"] == "POISONED"
    assert poisoned["stacks"] == 2
    assert poisoned["next_tick_at"] == 15
    assert poisoned["next_tick_in"] == 3
    assert poisoned["remaining_ticks"] == 23
    assert poisoned["ticks_fired"] == 1
    assert poisoned["gm_narration_hint"] == "Deadly green toxin."
    assert effects[1]["ad_hoc"] is True
    assert effects[1]["name"] == "Blessed"


async def test_mcp_all_doc_resources_readable_and_dockerfile_ships_docs(client, setup_test_db):
    seeded = await _seed_mcp_adventure()
    headers = {"Authorization": f"Bearer {seeded['token']}"}

    doc_uris = (
        "taleweaver://docs/world-builder-syntax",
        "taleweaver://docs/blueprint-manual",
        "taleweaver://docs/scripting-engine",
        "taleweaver://docs/adventure-format",
    )
    for uri in doc_uris:
        res = await client.post(
            "/mcp",
            json=_rpc("resources/read", {"uri": uri}),
            headers=headers,
        )
        assert res.status_code == 200
        body = res.json()["result"]
        text = body["contents"][0]["text"]
        assert len(text) > 100, f"Empty doc for {uri}"

    dockerfile = (Path(PROJECT_ROOT) / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY docs/ ./docs/" in dockerfile


async def _seed_legacy_status_lab(tpl_id: str) -> None:
    consumables = [
        ("TPL_COND_POISON", "Vial of Viper Venom", {"hp": -5, "stamina": -5}, "POISON"),
        ("TPL_COND_SICK", "Contaminated Petri Broth", {"hp": -3}, "SICK"),
        ("TPL_COND_HUNGER", "Hollow-Belly Tincture", {"stamina": -15}, "HUNGER"),
        ("TPL_COND_REGEN", "Verdant Regen Tonic", {"hp": 5}, "REGEN"),
        ("TPL_COND_ANTIDOTE", "Emerald Antidote", {"hp": 10}, "ANTIDOTE"),
        ("TPL_COND_MEDICINE", "Feverfew Medicine", {"hp": 10}, "MEDICINE"),
        ("TPL_COND_RATION", "Hearty Lab Stew", {"hp": 10}, "RATION"),
        ("TPL_COND_PANACEA", "Universal Panacea", {"hp": 30}, "PANACEA"),
    ]
    async with TestSessionLocal() as db:
        db.add(
            WorldEntity(
                id="STATUS_LAB_GUIDE",
                template_id=tpl_id,
                entity_type="OBJECT",
                item_type="READABLE",
                name="Status QA Guide",
                description="QA handbook.",
                current_scene_id="STATUS_LAB",
                metadata_json={"text_log_content": "Legacy guide", "text_log_format": "DOCUMENT"},
            )
        )
        db.add_all(
            [
                WorldEntity(
                    id=eid,
                    template_id=tpl_id,
                    entity_type="OBJECT",
                    item_type="CONSUMABLE",
                    name=name,
                    description=f"Legacy {name}.",
                    current_scene_id="STATUS_LAB",
                    metadata_json={
                        "effects": eff,
                        "on_interact_script": f"status_lab_drink('{key}')",
                    },
                )
                for eid, name, eff, key in consumables
            ]
        )
        await db.commit()


def _native_migration_ops() -> list[dict]:
    return [
        {
            "op": "set_status_effect",
            "id": "POISONED",
            "name": "Poisoned",
            "category": "poison",
            "duration_ticks": None,
            "tick_interval_ticks": 5,
            "tick_effects": {"hp": -5},
            "cure_tags": ["antidote", "panacea"],
            "gm_narration_hint": "Viper poison burns in the protagonist's veins.",
        },
        {
            "op": "set_status_effect",
            "id": "SICK",
            "name": "Sick",
            "category": "disease",
            "duration_ticks": None,
            "tick_interval_ticks": 5,
            "tick_effects": {"hp": -3},
            "cure_tags": ["medicine", "panacea"],
        },
        {
            "op": "set_status_effect",
            "id": "HUNGRY",
            "name": "Hungry",
            "category": "need",
            "duration_ticks": None,
            "tick_interval_ticks": 5,
            "tick_effects": {"hp": -2},
            "cure_tags": ["food", "panacea"],
        },
        {
            "op": "set_status_effect",
            "id": "REGENERATING",
            "name": "Regenerating",
            "category": "buff",
            "duration_ticks": 25,
            "tick_interval_ticks": 5,
            "max_ticks": 5,
            "tick_effects": {"hp": 4},
            "cure_tags": ["panacea"],
        },
        {
            "op": "update",
            "target_type": "object",
            "target_id": "TPL_COND_POISON",
            "effects": {"hp": -5, "stamina": -5},
            "apply_status_effects": [{"effect_id": "POISONED", "stacks": 1, "chance": 1.0}],
            "on_consume_text": "Liquid fire floods your veins!",
            "on_interact_script": "",
        },
        {
            "op": "update",
            "target_type": "object",
            "target_id": "TPL_COND_SICK",
            "effects": {"hp": -3},
            "apply_status_effects": [{"effect_id": "SICK", "stacks": 1, "chance": 1.0}],
            "on_consume_text": "A clammy fever washes over you.",
            "on_interact_script": "",
        },
        {
            "op": "update",
            "target_type": "object",
            "target_id": "TPL_COND_HUNGER",
            "effects": {"stamina": -15},
            "apply_status_effects": [{"effect_id": "HUNGRY", "stacks": 1, "chance": 1.0}],
            "on_interact_script": "",
        },
        {
            "op": "update",
            "target_type": "object",
            "target_id": "TPL_COND_REGEN",
            "effects": {"hp": 5},
            "apply_status_effects": [{"effect_id": "REGENERATING", "stacks": 1, "chance": 1.0}],
            "on_interact_script": "",
        },
        {
            "op": "update",
            "target_type": "object",
            "target_id": "TPL_COND_ANTIDOTE",
            "effects": {"hp": 10},
            "cure_status_effects": ["POISONED"],
            "cure_tags": ["antidote"],
            "on_consume_text": "The Emerald Antidote neutralizes the venom!",
            "on_interact_script": "",
        },
        {
            "op": "update",
            "target_type": "object",
            "target_id": "TPL_COND_MEDICINE",
            "effects": {"hp": 10},
            "cure_status_effects": ["SICK"],
            "cure_tags": ["medicine"],
            "on_interact_script": "",
        },
        {
            "op": "update",
            "target_type": "object",
            "target_id": "TPL_COND_RATION",
            "effects": {"hp": 10},
            "cure_status_effects": ["HUNGRY"],
            "cure_tags": ["food"],
            "on_interact_script": "",
        },
        {
            "op": "update",
            "target_type": "object",
            "target_id": "TPL_COND_PANACEA",
            "effects": {"hp": 30},
            "cure_categories": ["poison", "disease", "need", "ailment", "debuff", "curse"],
            "cure_tags": ["panacea"],
            "on_interact_script": "",
        },
        {
            "op": "update",
            "target_type": "scene",
            "target_id": "STATUS_LAB",
            "helpers_script": (
                "def status_lab_open_console():\n"
                "    tw.player.add_status_effect('POISONED', source_id='COND_CONSOLE')\n"
            ),
        },
    ]


async def _build_playtest_manager(db, tpl_id: str, user_id: str) -> SimpleNamespace:
    tpl = await db.get(AdventureTemplate, tpl_id)
    assert tpl is not None
    ents = (
        (
            await db.execute(
                select(WorldEntity).where(
                    WorldEntity.template_id == tpl_id,
                    WorldEntity.item_type == "CONSUMABLE",
                )
            )
        )
        .scalars()
        .all()
    )
    inv = [
        {
            "id": e.id,
            "name": e.name,
            "entity_type": "OBJECT",
            "item_type": "CONSUMABLE",
            **dict(e.metadata_json or {}),
        }
        for e in ents
    ]
    play_avatar = Avatar(
        user_id=user_id,
        template_id=tpl_id,
        name="Tester",
        role="QA",
        hp=100,
        max_hp=100,
        stamina=100,
        max_stamina=100,
        mana=50,
        max_mana=50,
        inventory=inv,
        status_effects=[],
    )
    db.add(play_avatar)
    await db.flush()
    session = GameSession(
        user_id=user_id,
        avatar_id=play_avatar.id,
        template_id=tpl_id,
        adventure_title=tpl.title,
        status="active",
    )
    db.add(session)
    await db.flush()
    state = SessionState(
        session_id=session.id,
        user_id=user_id,
        template_id=tpl_id,
        avatar_id=play_avatar.id,
        current_scene_id="STATUS_LAB",
        in_game_time=0,
        time_system="relative",
        entity_states={
            SESSION_MANIFEST_SNAPSHOT_KEY: {"adventure": {"status_effects": tpl.status_effects}}
        },
    )
    db.add(state)
    await db.commit()
    runner = ScriptRunner([])

    async def _build_ctx():
        return GameContext(
            avatar_data={
                "name": play_avatar.name,
                "hp": play_avatar.hp,
                "max_hp": play_avatar.max_hp,
                "mana": play_avatar.mana,
                "max_mana": play_avatar.max_mana,
                "stamina": play_avatar.stamina,
                "max_stamina": play_avatar.max_stamina,
                "status_effects": list(play_avatar.status_effects or []),
            },
            current_scene_id="STATUS_LAB",
            entities={},
            status_catalog={e["id"]: e for e in tpl.status_effects},
        )

    async def _save_chat(_role: str, _content: str) -> None:
        return None

    async def _apply_changeset(_changeset) -> list:
        return []

    return SimpleNamespace(
        db=db,
        session=session,
        state=state,
        avatar=play_avatar,
        adventure=tpl,
        script_runner=runner,
        _get_script_runner=lambda: runner,
        _build_script_context=_build_ctx,
        _save_chat_message=_save_chat,
        _apply_script_changeset=_apply_changeset,
        combat=SimpleNamespace(_last_consumable_deltas={}),
    )


async def test_status_lab_native_migration_and_playtest_e2e(client, setup_test_db):
    seeded = await _seed_mcp_adventure()
    tok = seeded["token"]
    tpl_id = seeded["template_id"]
    await _seed_legacy_status_lab(tpl_id)

    apply_res = (
        await _call(
            client,
            tok,
            "apply_adventure_changes",
            {"adventure": tpl_id, "operations": _native_migration_ops(), "commit": True},
        )
    )["structuredContent"]
    assert apply_res["committed"] is True
    assert apply_res["new_error_count"] == 0

    val_res = (await _call(client, tok, "validate_adventure", {"adventure": tpl_id}))[
        "structuredContent"
    ]
    assert val_res["error_count"] == 0

    async with TestSessionLocal() as db:
        manager = await _build_playtest_manager(db, tpl_id, seeded["user_id"])
        avatar, state, tpl = manager.avatar, manager.state, manager.adventure

        # 1) Consume Vial of Viper Venom (-5 HP immediately, POISONED applied)
        venom_res = await execute_protagonist_consume(manager, "Vial of Viper Venom")
        assert venom_res["found"] is True
        assert avatar.hp == 95
        assert avatar.status_effects[0]["effect_id"] == "POISONED"

        # 2) Check GM prompt block reflects active POISONED
        prompt_block = status_effects_prompt_block(
            avatar.status_effects,
            {e["id"]: e for e in tpl.status_effects},
            elapsed_ticks=get_elapsed_ticks(state),
            time_system="relative",
        )
        assert "Poisoned [poison]" in prompt_block
        assert "Viper poison burns" in prompt_block

        # 3) Advance clock 3x +5m -> -15 HP (95 -> 80) and ticks_fired == 3
        for _ in range(3):
            set_elapsed_ticks(state, get_elapsed_ticks(state) + 5)
            await run_due_time_events(manager)
        assert avatar.hp == 80
        assert avatar.status_effects[0]["ticks_fired"] == 3
        await db.commit()

        # Verify via MCP get_session_state
        mcp_state = (
            await _call(client, tok, "get_session_state", {"session_id": manager.session.id})
        )["structuredContent"]
        assert mcp_state["state"]["elapsed_ticks"] == 15
        assert mcp_state["avatar"]["status_effects"][0]["ticks_fired"] == 3

        # 4) Consume Emerald Antidote -> cures POISONED and heals +10 HP (80 -> 90)
        anti_res = await execute_protagonist_consume(manager, "Emerald Antidote")
        assert anti_res["found"] is True
        assert avatar.hp == 90
        assert avatar.status_effects == []

        # 5) Consume Verdant Regen Tonic (+5 HP -> 95) and tick 5x +5m, then expires
        avatar.hp = 70
        regen_res = await execute_protagonist_consume(manager, "Verdant Regen Tonic")
        assert regen_res["found"] is True
        assert avatar.hp == 75
        for _ in range(5):
            set_elapsed_ticks(state, get_elapsed_ticks(state) + 5)
            await run_due_time_events(manager)
        assert avatar.hp == 95
        assert avatar.status_effects == []

        # 6) Consume Petri Broth + Hollow-Belly Tincture -> Panacea clears both categories
        await execute_protagonist_consume(manager, "Contaminated Petri Broth")
        await execute_protagonist_consume(manager, "Hollow-Belly Tincture")
        assert {e["effect_id"] for e in avatar.status_effects} == {"SICK", "HUNGRY"}
        await execute_protagonist_consume(manager, "Universal Panacea")
        assert avatar.status_effects == []

        clock = read_clock(dict(state.entity_states or {}))
        new_ticks, _ = apply_clock_ops(get_elapsed_ticks(state), clock, [])
        assert new_ticks == 40
        assert json.loads(json.dumps(mcp_state))["avatar"]["name"] == "Tester"
