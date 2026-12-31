"""Item resources: charges, ammo, fuel, durability (#307 Stage 1)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from backend.api.routes.adventures.editing.ai_fix_patches import _patch_object_fields
from backend.api.routes.adventures.editing.entity_create import create_template_entity
from backend.api.routes.adventures.editing.entity_update.item import update_item
from backend.api.routes.adventures.editing.payload import _object_extras
from backend.api.routes.adventures.editing.schemas import EntityCreateRequest, EntityUpdateRequest
from backend.api.routes.adventures.entity_transfer_service import (
    export_entity_bundle,
    import_entity_bundle,
)
from backend.api.routes.adventures.unlock_service import SwitchFlip, SwitchFlipRunner
from backend.core.script_validator import check_scripts_and_guards
from backend.core.world_validation.context import ValidationContext
from backend.core.world_validation.features import check_feature_switches
from backend.engine.adventures.adventure_exporter import _normalize_exported_object_metadata
from backend.engine.adventures.entity_bundle import unpack_entity_bundle
from backend.engine.blueprint import analyze_blueprint, apply_blueprint
from backend.engine.features.content import content_flags
from backend.engine.features.rules import are_item_resources_enabled
from backend.engine.features.settings import resolve_features
from backend.engine.interaction.item_resource_flow import apply_changeset_depletions
from backend.engine.manifest_apply.objects import EFFECT_KEYS, object_metadata
from backend.engine.rules.item_resources import (
    DEFAULT_RESOURCE_LABEL,
    ITEM_RESOURCE_KEY,
    RESOURCE_CURRENT_STATE_KEY,
    effective_resource_current,
    effective_resource_view,
    empty_resource_message,
    format_resource_badge,
    format_resource_prompt,
    has_item_resource,
    item_resource_of,
    normalize_item_resource,
    store_item_resource,
)
from backend.engine.scripting.context import GameContext
from backend.engine.scripting.runner import ScriptRunner
from backend.engine.sessions.memory_manager import MemoryManager
from backend.engine.sessions.sheet_snapshot import _sync_inventory
from backend.engine.turn.combat.player_actions import CombatPlayerMixin
from backend.engine.turn.consumable_flow import execute_protagonist_consume
from backend.engine.turn.turn_interactions import TurnInteractionsManager
from backend.engine.world.world_object_schema import WorldObjectSchema
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal


async def _add_session_rows(
    db,
    *,
    sid: str,
    template_id: str,
    scene_id: str,
    features: dict | None = None,
    inventory: list | None = None,
    equipment: dict | None = None,
    entity_states: dict | None = None,
) -> tuple[User, AdventureTemplate, SessionState, Avatar]:
    user = (await db.execute(select(User).limit(1))).scalars().first()
    adv = AdventureTemplate(id=template_id, title=template_id, owner_id=user.id, features=features)
    db.add(adv)
    db.add(WorldScene(id=scene_id, template_id=template_id, label="Room", description="Plain."))
    avatar = Avatar(
        user_id=user.id,
        template_id=template_id,
        name="Aria",
        hp=40,
        max_hp=100,
        stamina=30,
        max_stamina=100,
        mana=20,
        max_mana=100,
        inventory=list(inventory or []),
        equipment=dict(equipment or {}),
        status_effects=[],
    )
    db.add(avatar)
    await db.flush()
    state = SessionState(
        session_id=sid,
        user_id=user.id,
        template_id=template_id,
        avatar_id=avatar.id,
        current_scene_id=scene_id,
        entity_states=dict(entity_states or {}),
    )
    db.add(state)
    return user, adv, state, avatar


def _stub_manager(
    *,
    adventure: object | None = None,
    avatar: object | None = None,
    state: object | None = None,
    db: object | None = None,
) -> SimpleNamespace:
    adv = adventure if adventure is not None else SimpleNamespace(features=None)
    st = (
        state
        if state is not None
        else SimpleNamespace(session_id="sess-res", current_scene_id="ROOM", entity_states={})
    )
    mgr = SimpleNamespace(
        adventure=adv,
        avatar=avatar,
        state=st,
        db=db,
        game_id=getattr(st, "session_id", "sess-res"),
        _get_script_runner=ScriptRunner,
        _build_script_context=AsyncMock(return_value=GameContext(avatar_data={"name": "Aria"})),
        _apply_script_changeset=AsyncMock(return_value=[]),
        _save_chat_message=AsyncMock(),
    )
    return mgr


# ── Normalization & Helpers ──────────────────────────────────────────────────


def test_normalize_and_effective_resource_helpers() -> None:
    assert normalize_item_resource(None) is None
    assert normalize_item_resource({"max": 0}) is None
    assert normalize_item_resource({"max": True}) is None

    cfg = normalize_item_resource(
        {"label": "  Oil  ", "max": 5, "current": 99, "cost_per_use": -3, "empty_message": " Dry! "}
    )
    assert cfg == {
        "label": "Oil",
        "max": 5,
        "current": 5,
        "cost_per_use": 0,
        "empty_message": "Dry!",
    }

    defaulted = normalize_item_resource({"max": 4})
    assert defaulted == {
        "label": DEFAULT_RESOURCE_LABEL,
        "max": 4,
        "current": 4,
        "cost_per_use": 1,
        "empty_message": "",
    }

    # CONSTRUCTABLE recipes never carry resources
    recipe = {
        "id": "REC_1",
        "item_type": "CONSTRUCTABLE",
        "metadata_json": {ITEM_RESOURCE_KEY: {"max": 3}},
    }
    assert item_resource_of(recipe) is None
    assert has_item_resource(recipe) is False
    meta_copy: dict = {ITEM_RESOURCE_KEY: {"max": 3}}
    assert store_item_resource(meta_copy, {"max": 3}, item_type="CONSTRUCTABLE") is None
    assert ITEM_RESOURCE_KEY not in meta_copy

    # Session entity_states override leaves template metadata untouched
    lantern = {
        "id": "LANTERN",
        "name": "Brass Lantern",
        "item_type": "TOOL",
        "metadata_json": {ITEM_RESOURCE_KEY: {"label": "Oil", "max": 5, "current": 5}},
    }
    states = {"LANTERN": {RESOURCE_CURRENT_STATE_KEY: 2}}
    assert effective_resource_current(lantern, states) == 2
    assert lantern["metadata_json"][ITEM_RESOURCE_KEY]["current"] == 5
    view = effective_resource_view(lantern, states)
    assert view is not None
    assert view["is_empty"] is False
    assert format_resource_badge(view) == "2/5"
    assert format_resource_prompt(view) == "Oil 2/5"
    assert "no oil left" in empty_resource_message(lantern, view)


# ── Feature Module & Validator ───────────────────────────────────────────────


def test_feature_module_and_validator_warning() -> None:
    plain_manifest = {"objects": [{"id": "ROCK", "item_type": "PICKABLE"}]}
    res_manifest = {
        "objects": [
            {
                "id": "LANTERN",
                "item_type": "TOOL",
                "metadata_json": {ITEM_RESOURCE_KEY: {"label": "Oil", "max": 5}},
            }
        ]
    }
    recipe_manifest = {
        "objects": [
            {
                "id": "REC",
                "item_type": "CONSTRUCTABLE",
                "metadata_json": {ITEM_RESOURCE_KEY: {"label": "Oil", "max": 5}},
            }
        ]
    }

    assert (
        resolve_features(None, content_flags({}, [], [], objects=plain_manifest["objects"]))[
            "item_resources"
        ]
        is False
    )
    assert (
        resolve_features(None, content_flags({}, [], [], objects=recipe_manifest["objects"]))[
            "item_resources"
        ]
        is False
    )
    assert (
        resolve_features(None, content_flags({}, [], [], objects=res_manifest["objects"]))[
            "item_resources"
        ]
        is True
    )
    assert are_item_resources_enabled(SimpleNamespace(features={"item_resources": "off"})) is False
    assert are_item_resources_enabled(SimpleNamespace(features=None)) is True

    ctx = ValidationContext.from_payload(
        {
            "adventure": {"features": {"item_resources": "off"}},
            "objects": [{**obj, "entity_type": "OBJECT"} for obj in res_manifest["objects"]],
        }
    )
    findings = check_feature_switches(ctx)
    assert any(
        f.code == "feature_off_has_content" and "Item resources" in f.message for f in findings
    )


# ── Consumable Multi-Use Flow ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_multi_use_consumable_stays_until_depleted_then_blocks(
    auth_client, setup_test_db
) -> None:
    async with TestSessionLocal() as db:
        flask = {
            "id": "FLASK",
            "name": "Healing Flask",
            "item_type": "CONSUMABLE",
            "effects": {"hp": 10},
            "metadata_json": {
                "effects": {"hp": 10},
                ITEM_RESOURCE_KEY: {
                    "label": "Sips",
                    "max": 2,
                    "current": 2,
                    "cost_per_use": 1,
                    "empty_message": "The flask is bone dry.",
                },
                "on_depleted_text": "You drain the last drop.",
                "on_depleted_script": "tw.vars.set('flask_empty', True)",
            },
        }
        _user, adv, state, avatar = await _add_session_rows(
            db, sid="sess-flask", template_id="tpl-flask", scene_id="ROOM", inventory=[flask]
        )
        ent = WorldEntity(
            id="FLASK",
            session_id="sess-flask",
            entity_type="OBJECT",
            name="Healing Flask",
            description="A sturdy flask.",
            current_scene_id="ROOM",
            is_in_inventory=True,
            item_type="CONSUMABLE",
            metadata_json=dict(flask["metadata_json"]),
        )
        db.add(ent)
        await db.commit()

        ctx = GameContext(avatar_data={"name": "Aria"}, script_vars={})
        mgr = _stub_manager(adventure=adv, avatar=avatar, state=state, db=db)
        mgr._build_script_context = AsyncMock(return_value=ctx)

        # First sip: stays in inventory, persists resource_current=1, template untouched
        first = await execute_protagonist_consume(mgr, "FLASK")
        assert first["found"] is True
        assert "Sips: 1/2 left" in first["message"]
        assert len(avatar.inventory) == 1
        assert state.entity_states["FLASK"][RESOURCE_CURRENT_STATE_KEY] == 1
        assert ent.metadata_json[ITEM_RESOURCE_KEY]["current"] == 2
        assert first["extra_messages"] == []

        # Second sip: hits 0, removed from inventory, fires on_depleted text + script
        second = await execute_protagonist_consume(mgr, "FLASK")
        assert second["found"] is True
        assert avatar.inventory == []
        assert state.entity_states["FLASK"][RESOURCE_CURRENT_STATE_KEY] == 0
        assert any("last drop" in str(m) for m in second["extra_messages"])
        assert ctx.vars.get("flask_empty") is True

        # Put empty flask back: blocked with custom empty_message
        avatar.inventory = [flask]
        blocked = await execute_protagonist_consume(mgr, "FLASK")
        assert blocked["found"] is True
        assert blocked["blocked"] is True
        assert blocked["message"] == "The flask is bone dry."


# ── Weapon Combat Spending ───────────────────────────────────────────────────


class _FakeCombatHarness(CombatPlayerMixin):
    def __init__(self, manager: SimpleNamespace, avatar: Avatar, weapon: dict) -> None:
        self.manager = manager
        self.adventure = manager.adventure
        self.avatar = avatar
        self._weapon = weapon

    async def _player_weapon_profile(self, weapon_hint: str) -> dict | None:
        return dict(self._weapon)

    def _player_view(self, combat: dict) -> dict:
        return {"id": "PLAYER", "name": "Aria", "modifiers": {}}

    def _apply_player_view(self, combat: dict, player: dict) -> None:
        pass

    def _append_combat_log(self, combat: dict, *args, **kwargs) -> None:
        pass

    def _rally_allies(self, combat: dict, enemy: dict) -> None:
        pass

    def _persist_enemy_resources(self, enemy: dict) -> None:
        pass


@pytest.mark.asyncio
async def test_weapon_attack_spends_resource_and_blocks_without_stamina_cost(
    auth_client, setup_test_db
) -> None:
    async with TestSessionLocal() as db:
        _user, adv, state, avatar = await _add_session_rows(
            db, sid="sess-bow", template_id="tpl-bow", scene_id="ROOM"
        )
        weapon = {
            "id": "CROSSBOW",
            "name": "Heavy Crossbow",
            "category": "RANGED",
            "hit_stat": "dexterity",
            "dice": "1d8",
            "cost_type": "stamina",
            "cost": 5,
            "effects": [],
            "metadata_json": {
                ITEM_RESOURCE_KEY: {
                    "label": "Bolts",
                    "max": 1,
                    "current": 1,
                    "cost_per_use": 1,
                    "empty_message": "Out of bolts!",
                },
                "on_depleted_text": "Click! Your quiver is empty.",
            },
        }
        mgr = _stub_manager(adventure=adv, avatar=avatar, state=state, db=db)
        harness = _FakeCombatHarness(mgr, avatar, weapon)
        combat = {
            "target_id": "GOBLIN",
            "enemies": [{"id": "GOBLIN", "name": "Goblin", "hp": 30, "ac": 10, "engaged": True}],
        }

        # Too tired to shoot: neither the bolt nor the stamina is spent
        full_stamina, avatar.stamina = avatar.stamina, 4
        tired = await harness._player_attack(combat, "GOBLIN")
        assert "Not enough stamina" in tired["error"]
        assert RESOURCE_CURRENT_STATE_KEY not in (state.entity_states or {}).get("CROSSBOW", {})
        assert avatar.stamina == 4
        avatar.stamina = full_stamina

        # Attack 1: spends last bolt and stamina, appends depletion text
        res1 = await harness._player_attack(combat, "GOBLIN")
        assert "error" not in res1
        assert state.entity_states["CROSSBOW"][RESOURCE_CURRENT_STATE_KEY] == 0
        assert avatar.stamina == 25
        assert "Click! Your quiver is empty." in res1["text"]

        # Attack 2: blocked by empty weapon without spending stamina
        res2 = await harness._player_attack(combat, "GOBLIN")
        assert res2["error"] == "Out of bolts!"
        assert avatar.stamina == 25


# ── Switch Flip Spending & Free Return ───────────────────────────────────────


@pytest.mark.asyncio
async def test_switch_flip_api_and_slash_spend_on_non_initial_and_free_return(
    auth_client, setup_test_db
) -> None:
    async with TestSessionLocal() as db:
        user, adv, state, avatar = await _add_session_rows(
            db, sid="sess-sw", template_id="tpl-sw", scene_id="ROOM"
        )
        sw_meta = {
            "switch": {
                "states": ["OFF", "ON"],
                "state_labels": {"OFF": "Off", "ON": "On"},
                "initial_state": "OFF",
                "transitions": [],
                "outcomes": [],
            },
            ITEM_RESOURCE_KEY: {
                "label": "Fuel",
                "max": 1,
                "current": 1,
                "cost_per_use": 1,
                "empty_message": "No fuel left.",
            },
        }
        lamp = WorldEntity(
            id="LAMP",
            session_id="sess-sw",
            entity_type="OBJECT",
            name="Oil Lamp",
            description="A switchable lamp.",
            current_scene_id="ROOM",
            is_in_inventory=False,
            item_type="SWITCH",
            metadata_json=sw_meta,
        )
        db.add(lamp)
        await db.commit()

        mgr = _stub_manager(adventure=adv, avatar=avatar, state=state, db=db)
        mgr._apply_switch_outcomes = AsyncMock()
        mgr.db = db

        flip_ctx = GameContext(avatar_data={"name": "Aria"})
        # API flip OFF -> ON spends the 1 fuel
        flip_on = SwitchFlip(
            entity=lamp,
            config=sw_meta["switch"],
            transition={},
            gates={},
            target_state="ON",
            session_states=dict(state.entity_states or {}),
            entry={},
        )
        runner_on = SwitchFlipRunner(db, mgr, flip_on, flip_ctx)
        result_on = await runner_on.succeed(state, "Lamp lit.")
        assert result_on["switch_state"] == "ON"
        assert state.entity_states["LAMP"][RESOURCE_CURRENT_STATE_KEY] == 0

        # API flip ON -> OFF (initial_state) is free even at 0 fuel
        flip_off = SwitchFlip(
            entity=lamp,
            config=sw_meta["switch"],
            transition={},
            gates={},
            target_state="OFF",
            session_states=dict(state.entity_states or {}),
            entry=dict(state.entity_states["LAMP"]),
        )
        runner_off = SwitchFlipRunner(db, mgr, flip_off, flip_ctx)
        result_off = await runner_off.succeed(state, "Lamp snuffed.")
        assert result_off["switch_state"] == "OFF"

        # API flip OFF -> ON again at 0 fuel is blocked with 403
        flip_blocked = SwitchFlip(
            entity=lamp,
            config=sw_meta["switch"],
            transition={},
            gates={},
            target_state="ON",
            session_states=dict(state.entity_states or {}),
            entry=dict(state.entity_states["LAMP"]),
        )
        runner_blocked = SwitchFlipRunner(db, mgr, flip_blocked, flip_ctx)
        with pytest.raises(HTTPException) as exc:
            await runner_blocked.succeed(state, "Should fail.")
        assert exc.value.status_code == 403
        assert "No fuel left." in str(exc.value.detail)

        # Slash command /switch LAMP ON at 0 fuel returns the empty message
        im = TurnInteractionsManager(mgr)
        msg_blocked = await im._execute_switch_command("LAMP ON")
        assert msg_blocked == "No fuel left."

        # With fuel restored to 1, slash command spends it and turns lamp ON
        state.entity_states["LAMP"][RESOURCE_CURRENT_STATE_KEY] = 1
        msg_on = await im._execute_switch_command("LAMP ON")
        assert "On" in msg_on
        assert state.entity_states["LAMP"][RESOURCE_CURRENT_STATE_KEY] == 0

        # Slash command returning to initial_state OFF at 0 fuel succeeds for free
        msg_off = await im._execute_switch_command("LAMP OFF")
        assert "Off" in msg_off


# ── Scripting API & Depletion Hook ───────────────────────────────────────────


@pytest.mark.asyncio
async def test_script_api_and_changeset_depletions(auth_client, setup_test_db) -> None:
    async with TestSessionLocal() as db:
        _user, adv, state, avatar = await _add_session_rows(
            db, sid="sess-scr", template_id="tpl-scr", scene_id="ROOM"
        )
        wand_meta = {
            ITEM_RESOURCE_KEY: {"label": "Charges", "max": 3, "current": 2, "cost_per_use": 1},
            "on_depleted_text": "The wand goes dark.",
            "on_depleted_script": "tw.vars.set('wand_spent', True)",
        }
        wand = WorldEntity(
            id="WAND",
            session_id="sess-scr",
            entity_type="OBJECT",
            name="Arcane Wand",
            description="Crackling oak.",
            current_scene_id="ROOM",
            is_in_inventory=True,
            item_type="TOOL",
            metadata_json=wand_meta,
        )
        db.add(wand)
        await db.commit()

        ctx = GameContext(
            avatar_data={"name": "Aria"},
            entities={
                "WAND": {
                    "id": "WAND",
                    "name": "Arcane Wand",
                    "entity_type": "OBJECT",
                    "item_type": "TOOL",
                    "metadata_json": dict(wand_meta),
                }
            },
        )
        obj = ctx.objects.get("WAND")
        assert obj.resource_label == "Charges"
        assert obj.resource_max == 3
        assert obj.resource_current == 2
        assert obj.charges == 2
        assert obj.is_empty is False
        assert obj.resource is not None and obj.resource["current"] == 2

        assert ctx.objects.spend("WAND", 1) is True
        assert obj.charges == 1
        assert ctx.objects.spend("WAND", 2) is False
        assert obj.charges == 1
        assert obj.spend() is True
        assert obj.is_empty is True
        assert ctx.objects.is_empty("WAND") is True
        assert "WAND" in ctx.changeset.depleted_item_ids

        mgr = _stub_manager(adventure=adv, avatar=avatar, state=state, db=db)
        hook_ctx = GameContext(avatar_data={"name": "Aria"}, script_vars={})
        mgr._build_script_context = AsyncMock(return_value=hook_ctx)
        msgs = await apply_changeset_depletions(mgr, ctx.changeset.depleted_item_ids)
        assert any("wand goes dark" in str(m) for m in msgs)
        assert hook_ctx.vars.get("wand_spent") is True

        # Refill & direct assignment
        assert ctx.objects.refill("WAND", 2) == 2
        assert obj.charges == 2
        assert obj.refill() == 3
        obj.charges = 1
        assert obj.resource_current == 1
        assert obj.set_resource(99) == 3


# ── Sheet Snapshot & Prompt Projection ───────────────────────────────────────


def test_sheet_snapshot_and_memory_manager_prompt_gating() -> None:
    lantern = {
        "id": "LANTERN",
        "name": "Brass Lantern",
        "description": "Warm light.",
        "item_type": "TOOL",
        "metadata_json": {ITEM_RESOURCE_KEY: {"label": "Fuel", "max": 5, "current": 5}},
    }
    plain = {"id": "ROCK", "name": "Smooth Rock", "item_type": "PICKABLE", "metadata_json": {}}
    avatar = Avatar(name="Aria", inventory=[lantern, plain], equipment={}, status_effects=[])
    states = {"LANTERN": {RESOURCE_CURRENT_STATE_KEY: 3}}

    synced = _sync_inventory(avatar, {}, {}, states)
    assert synced[0]["resource"]["current"] == 3
    assert synced[0]["resource"]["max"] == 5
    assert "resource" not in synced[1]

    sheet_on = MemoryManager.build_character_sheet(
        avatar, entity_states=states, include_item_resources=True
    )
    assert sheet_on["inventory"][0]["resource"] == "Fuel 3/5"
    assert "resource" not in sheet_on["inventory"][1]

    sheet_off = MemoryManager.build_character_sheet(
        avatar, entity_states=states, include_item_resources=False
    )
    assert "resource" not in sheet_off["inventory"][0]


# ── Engine Change Propagation & Validator ────────────────────────────────────


def test_schema_blueprint_export_and_script_validator() -> None:
    schema_obj = WorldObjectSchema(
        id="LANTERN",
        name="Brass Lantern",
        item_type="TOOL",
        description="A lantern.",
        start_scene_id="CELL",
        is_hidden=False,
        is_portable=True,
        spatial_position="on the table",
        resource={
            "label": "Oil",
            "max": 5,
            "current": 3,
            "cost_per_use": 1,
            "empty_message": "No oil.",
        },
        on_depleted_script="tw.vars.set('dark', True)",
        on_depleted_text="Darkness falls.",
    )
    meta = object_metadata(schema_obj.model_dump(), {k: None for k in EFFECT_KEYS})
    assert meta[ITEM_RESOURCE_KEY]["label"] == "Oil"
    assert meta[ITEM_RESOURCE_KEY]["current"] == 3
    assert meta["on_depleted_script"] == "tw.vars.set('dark', True)"
    assert meta["on_depleted_text"] == "Darkness falls."

    # Example matches docs/world-builder-blueprint-manual.md
    bp = """
[Scene: CELL] Cell
A cold cell.

[Item: BRASS_LANTERN] Brass Lantern
in: CELL
type: TOOL
resource: Oil: 3/5 | cost: 1 | empty: The lantern sputters out of oil.
on_depleted_text: Your lantern finally runs dry.
"""
    blueprint, _missing = analyze_blueprint(bp)
    assert blueprint.errors == []
    manifest = {
        "adventure": {},
        "scenes": [{"id": "CELL"}],
        "npcs": [],
        "objects": [{"id": "BRASS_LANTERN"}],
        "exits": [],
    }
    apply_blueprint(manifest, blueprint)
    assert manifest["objects"][0][ITEM_RESOURCE_KEY] == {
        "label": "Oil",
        "max": 5,
        "current": 3,
        "cost_per_use": 1,
        "empty_message": "The lantern sputters out of oil.",
    }
    assert manifest["objects"][0]["on_depleted_text"] == "Your lantern finally runs dry."

    exported = {
        "id": "BRASS_LANTERN",
        "item_type": "TOOL",
        "metadata_json": {
            ITEM_RESOURCE_KEY: {"label": "Oil", "max": 5, "current": 3, "cost_per_use": 1},
            "on_depleted_script": "tw.flags.set('DARK')",
            "on_depleted_text": "Out!",
        },
    }
    _normalize_exported_object_metadata(exported)
    assert exported[ITEM_RESOURCE_KEY]["label"] == "Oil"
    assert exported["on_depleted_script"] == "tw.flags.set('DARK')"
    assert exported["on_depleted_text"] == "Out!"

    bad_manifest = {
        "objects": [
            {
                "id": "BAD_LAMP",
                "item_type": "TOOL",
                "metadata_json": {"on_depleted_script": "if True print('oops')"},
            }
        ]
    }
    findings = check_scripts_and_guards(bad_manifest)
    assert any(
        f.context.get("field") == "on_depleted_script" or "on_depleted_script" in f.message
        for f in findings
    )


@pytest.mark.asyncio
async def test_editor_create_update_bundle_and_ai_fix(auth_client, setup_test_db) -> None:
    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).limit(1))).scalars().first()
        adv = AdventureTemplate(id="tpl-res-ed", title="Res Adv", owner_id=user.id)
        adv2 = AdventureTemplate(id="tpl-res-ed2", title="Res Adv 2", owner_id=user.id)
        db.add_all([adv, adv2])
        db.add(WorldScene(id="CELL", template_id="tpl-res-ed", label="Cell", description="Cold."))
        db.add(WorldScene(id="CELL", template_id="tpl-res-ed2", label="Cell", description="Cold."))
        await db.commit()

        ent = await create_template_entity(
            db,
            "tpl-res-ed",
            EntityCreateRequest(
                entity_type="OBJECT",
                entity_id="TORCH",
                scene_id="CELL",
                name="Torch",
                description="Pine torch.",
                item_type="TOOL",
                resource={"label": "Burn", "max": 4, "current": 4, "cost_per_use": 1},
                on_depleted_script="tw.vars.set('torch_out', True)",
                on_depleted_text="The torch dies.",
            ),
        )
        await db.commit()
        assert _object_extras(ent)[ITEM_RESOURCE_KEY]["label"] == "Burn"
        assert ent.metadata_json["on_depleted_script"] == "tw.vars.set('torch_out', True)"

        await update_item(
            db,
            "tpl-res-ed",
            adv,
            ent,
            EntityUpdateRequest(
                target_type="object",
                target_id="TORCH",
                resource={"label": "Fuel", "max": 6, "current": 5, "cost_per_use": 1},
                on_depleted_text="Out of fuel.",
            ),
        )
        assert ent.metadata_json[ITEM_RESOURCE_KEY]["max"] == 6
        assert ent.metadata_json["on_depleted_text"] == "Out of fuel."

        # .twe bundle round-trip preserves normalized resource
        raw_bundle = export_entity_bundle(adv, ent)
        bundle = unpack_entity_bundle(raw_bundle)
        imported = await import_entity_bundle(db, adv2, bundle, target_scene_id="CELL")
        imp_ent = (
            (
                await db.execute(
                    select(WorldEntity).where(
                        WorldEntity.template_id == "tpl-res-ed2",
                        WorldEntity.id == imported.entity_id,
                    )
                )
            )
            .scalars()
            .first()
        )
        assert imp_ent.metadata_json[ITEM_RESOURCE_KEY]["label"] == "Fuel"
        assert imp_ent.metadata_json[ITEM_RESOURCE_KEY]["max"] == 6

        # AI fix patch updates and clears resource
        _patch_object_fields(
            ent, {"resource": {"label": "Charges", "max": 3, "current": 2, "cost_per_use": 1}}
        )
        assert ent.metadata_json[ITEM_RESOURCE_KEY]["max"] == 3
        _patch_object_fields(ent, {"resource": None})
        assert ITEM_RESOURCE_KEY not in ent.metadata_json
