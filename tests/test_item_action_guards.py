"""Item action guards: allow or block item actions by condition (#305)."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from backend.api.routes.adventures.editing.entity_create import create_template_entity
from backend.api.routes.adventures.editing.entity_update.item import update_item
from backend.api.routes.adventures.editing.schemas import EntityCreateRequest, EntityUpdateRequest
from backend.api.routes.adventures.gameplay import mark_text_log_read
from backend.core.script_validator import check_scripts_and_guards
from backend.core.world_validation.context import ValidationContext
from backend.core.world_validation.features import check_feature_switches
from backend.engine.adventures.adventure_exporter import _normalize_exported_object_metadata
from backend.engine.blueprint import analyze_blueprint, apply_blueprint
from backend.engine.characters.hero_profile import script_avatar_data
from backend.engine.features.content import content_flags
from backend.engine.features.rules import are_action_guards_enabled
from backend.engine.interaction.action_guard_flow import check_equip_slash_guards
from backend.engine.interaction.npc_give import give_items_to_npc
from backend.engine.manifest_apply.objects import EFFECT_KEYS, object_metadata
from backend.engine.party.companion_inventory import transfer_companion_items
from backend.engine.party.companion_loadout import equip_companion, unequip_companion
from backend.engine.party.companion_recruit import recruit_companion_command, recruit_with_item
from backend.engine.party.party_state import PartyState, store_party
from backend.engine.rules.action_guards import (
    ACTION_GUARDS_KEY,
    action_guards_of,
    evaluate_action_guard,
    guard_syntax_errors,
    normalize_action_guards,
)
from backend.engine.rules.rule_engine import EntityMovement, GameEvent, InventoryItem, ItemHandover
from backend.engine.scripting.context import GameContext
from backend.engine.scripting.item_ops import INVENTORY_SCENE_ID
from backend.engine.turn.combat.player_actions import CombatPlayerMixin
from backend.engine.turn.consumable_flow import execute_protagonist_consume
from backend.engine.turn.guardrails.manager import TurnGuardrailsManager
from backend.engine.turn.turn_interactions import TurnInteractionsManager
from backend.engine.world.world_object_schema import WorldObjectSchema
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal


def _ctx(
    *,
    vars_: dict | None = None,
    flags: dict | None = None,
    equipment: dict | None = None,
    inventory: list | None = None,
    entities: dict | None = None,
) -> GameContext:
    avatar = {
        "name": "Aria",
        "hp": 50,
        "max_hp": 100,
        "inventory": list(inventory or []),
        "equipment": dict(equipment or {}),
    }
    return GameContext(
        avatar_data=avatar,
        entities=entities,
        script_vars=dict(vars_ or {}),
        story_flags=dict(flags or {}),
    )


async def _add_session_rows(
    db,
    *,
    sid: str,
    template_id: str,
    scene_id: str,
    scene_label: str = "Room",
    inventory: list | None = None,
    equipment: dict | None = None,
    entity_states: dict | None = None,
    user: User | None = None,
) -> tuple[User, SessionState, Avatar]:
    if user is None:
        user = (await db.execute(select(User).limit(1))).scalars().first()
    db.add(AdventureTemplate(id=template_id, title=template_id, owner_id=user.id))
    db.add(
        WorldScene(id=scene_id, template_id=template_id, label=scene_label, description="Plain.")
    )
    avatar = Avatar(
        user_id=user.id,
        template_id=template_id,
        name="Aria",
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
    return user, state, avatar


def _stub_manager(
    *,
    adventure: object | None = None,
    avatar: object | None = None,
    state: object | None = None,
    db: object | None = None,
    ctx: GameContext | None = None,
) -> SimpleNamespace:
    adv = adventure if adventure is not None else SimpleNamespace(features=None)
    st = (
        state
        if state is not None
        else SimpleNamespace(session_id="sess-guard", current_scene_id="ROOM", entity_states={})
    )
    mgr = SimpleNamespace(
        adventure=adv,
        avatar=avatar,
        state=st,
        db=db,
        game_id=getattr(st, "session_id", "sess-guard"),
        _build_script_context=AsyncMock(return_value=ctx or _ctx()),
        _save_chat_message=AsyncMock(),
    )
    return mgr


# ── Normalization & evaluation ───────────────────────────────────────────────


def test_normalize_action_guards_handles_dict_list_aliases_and_constructable() -> None:
    from_dict = normalize_action_guards(
        {
            "consume": {"expression": "tw.flags.get('ok')", "fail_message": "Nope."},
            "pick_up": "tw.vars.get('blessed')",
            "give": {"expression": "True"},
            "unknown": {"expression": "True"},
            "drop": {"expression": "   "},
        }
    )
    assert set(from_dict.keys()) == {"use", "pickup", "transfer"}
    assert from_dict["use"] == {"expression": "tw.flags.get('ok')", "fail_message": "Nope."}
    assert from_dict["pickup"] == {"expression": "tw.vars.get('blessed')", "fail_message": ""}

    from_list = normalize_action_guards(
        [{"action": "take", "expression": "True", "fail_message": "Locked."}]
    )
    assert from_list == {"pickup": {"expression": "True", "fail_message": "Locked."}}

    recipe = {
        "item_type": "CONSTRUCTABLE",
        "metadata_json": {ACTION_GUARDS_KEY: {"pickup": {"expression": "False"}}},
    }
    assert action_guards_of(recipe) == {}
    assert guard_syntax_errors({"use": {"expression": "def broken(:"}})


def test_evaluate_action_guard_allows_blocks_and_fails_open(
    caplog: pytest.LogCaptureFixture,
) -> None:
    item = {
        "id": "CUFFS",
        "name": "Iron Handcuffs",
        "metadata_json": {
            ACTION_GUARDS_KEY: {
                "unequip": {
                    "expression": "tw.flags.get('UNLOCKED')",
                    "fail_message": "The cuffs stay shut.",
                },
                "drop": {"expression": "False"},
            }
        },
    }
    allowed, reason = evaluate_action_guard(item, "unequip", _ctx(flags={"UNLOCKED": True}))
    assert (allowed, reason) == (True, None)

    blocked, custom = evaluate_action_guard(item, "unequip", _ctx(flags={"UNLOCKED": False}))
    assert blocked is False
    assert custom == "The cuffs stay shut."

    blocked_def, default_msg = evaluate_action_guard(item, "drop", _ctx())
    assert blocked_def is False
    assert default_msg == "Iron Handcuffs cannot be dropped right now."

    broken = {
        "id": "BROKEN",
        "name": "Glitched Orb",
        "metadata_json": {ACTION_GUARDS_KEY: {"use": {"expression": "1 / 0"}}},
    }
    with caplog.at_level(logging.WARNING):
        ok, err = evaluate_action_guard(broken, "use", _ctx())
    assert (ok, err) == (True, None)
    assert "allowing action" in caplog.text


# ── tw.player equipment API ──────────────────────────────────────────────────


def test_tw_player_equipment_api() -> None:
    avatar = SimpleNamespace(
        name="Aria",
        role="Rogue",
        description="",
        goal="",
        personality="",
        appearance="",
        tags=[],
        attributes={"strength": 10},
        hp=50,
        max_hp=50,
        mana=10,
        max_mana=10,
        stamina=10,
        max_stamina=10,
        talents=[],
        inventory=[],
        equipment={
            "MainHand": {"id": "IRON_BLADE", "name": "Iron Blade"},
            "Ring_1": {"id": "CURSED_RING", "name": "Cursed Ring"},
        },
    )
    data = script_avatar_data(avatar)
    ctx = GameContext(avatar_data=data)
    assert set(ctx.player.equipped_ids) == {"IRON_BLADE", "CURSED_RING"}
    assert ctx.player.equipped("mainhand")["id"] == "IRON_BLADE"
    assert ctx.player.equipped("Head") is None
    assert ctx.player.has_equipped("cursed_ring") is True
    assert ctx.player.has_equipped("Iron Blade") is True
    assert ctx.player.has_equipped("MISSING") is False
    assert ctx.player.equipped_slot("cursed ring") == "Ring_1"
    eq = ctx.player.equipment
    eq.clear()
    assert len(ctx.player.equipment) == 2


# ── Feature registry ─────────────────────────────────────────────────────────


def test_feature_module_auto_detection_and_validator_warning() -> None:
    guarded = {
        "id": "RING",
        "item_type": "WEARABLE",
        "metadata_json": {ACTION_GUARDS_KEY: {"unequip": {"expression": "False"}}},
    }
    assert content_flags({}, [], [], [], [guarded])["item_action_guards"] is True
    assert (
        content_flags({}, [], [], [], [{"id": "PLAIN", "item_type": "TOOL"}])["item_action_guards"]
        is False
    )
    assert (
        are_action_guards_enabled(SimpleNamespace(features={"item_action_guards": "off"})) is False
    )
    assert are_action_guards_enabled(SimpleNamespace(features=None)) is True

    ctx = ValidationContext.from_payload(
        {
            "adventure": {
                "rule_enforcement_mode": "rpg",
                "age_rating": 0,
                "features": {"item_action_guards": "off"},
            },
            "scenes": [],
            "npcs": [],
            "objects": [guarded],
        }
    )
    codes = [f.code for f in check_feature_switches(ctx)]
    assert "feature_off_has_content" in codes


# ── Equip / unequip / replacement guards ─────────────────────────────────────


async def test_equip_slash_guards_block_equip_unequip_and_replacement() -> None:
    old_ring = {
        "id": "CURSED_RING",
        "name": "Cursed Ring",
        "item_type": "WEARABLE",
        "wearable_slots": ["Ring_1"],
        "metadata_json": {
            ACTION_GUARDS_KEY: {
                "unequip": {"expression": "tw.flags.get('BLESSED')", "fail_message": "Stuck!"}
            }
        },
    }
    new_ring = {
        "id": "GOLD_RING",
        "name": "Gold Ring",
        "item_type": "WEARABLE",
        "wearable_slots": ["Ring_1"],
        "metadata_json": {
            ACTION_GUARDS_KEY: {
                "equip": {"expression": "tw.flags.get('WORTHY')", "fail_message": "Unworthy!"}
            }
        },
    }
    avatar = SimpleNamespace(inventory=[new_ring], equipment={"Ring_1": old_ring})
    mgr = _stub_manager(avatar=avatar, ctx=_ctx(flags={"BLESSED": False, "WORTHY": True}))

    # Replacing cursed ring checks old item's unequip guard first
    assert await check_equip_slash_guards(mgr, "/equip Gold Ring | Ring_1") == "Stuck!"
    assert await check_equip_slash_guards(mgr, "/unequip Ring_1") == "Stuck!"

    # Once blessed, replacement checks new item's equip guard
    mgr._build_script_context = AsyncMock(
        return_value=_ctx(flags={"BLESSED": True, "WORTHY": False})
    )
    assert await check_equip_slash_guards(mgr, "/equip Gold Ring | Ring_1") == "Unworthy!"

    # Once worthy too, allowed
    mgr._build_script_context = AsyncMock(
        return_value=_ctx(flags={"BLESSED": True, "WORTHY": True})
    )
    assert await check_equip_slash_guards(mgr, "/equip Gold Ring | Ring_1") is None


# ── Consumable & combat consume guards ───────────────────────────────────────


async def test_consumable_and_combat_consume_respect_use_guard() -> None:
    potion = {
        "id": "SEALED_ELIXIR",
        "name": "Sealed Elixir",
        "item_type": "CONSUMABLE",
        "effects": {"hp": 25},
        "metadata_json": {
            ACTION_GUARDS_KEY: {
                "use": {"expression": "False", "fail_message": "The wax seal will not break."}
            }
        },
    }
    avatar = SimpleNamespace(
        hp=20,
        max_hp=100,
        stamina=10,
        max_stamina=10,
        mana=10,
        max_mana=10,
        inventory=[potion],
        equipment={},
    )
    mgr = _stub_manager(avatar=avatar)
    mgr.avatar.hp = 20

    res = await execute_protagonist_consume(mgr, "Sealed Elixir")
    assert res["found"] is True
    assert res["blocked"] is True
    assert res["message"] == "The wax seal will not break."
    assert len(avatar.inventory) == 1
    assert avatar.hp == 20

    class _CombatStub(CombatPlayerMixin):
        def __init__(self) -> None:
            self.manager = mgr
            self.avatar = avatar

        def _find_consumable(self, _name: str):
            return potion

    combat_res = await _CombatStub()._player_consume({}, "Sealed Elixir")
    assert "wax seal" in combat_res["error"]


# ── Take, drop, container, give, companion & recruit paths ───────────────────


async def test_interaction_paths_enforce_guards_and_precedence(auth_client, setup_test_db) -> None:
    async with TestSessionLocal() as db:
        sid = "sess-guard-int"
        _user, state, avatar = await _add_session_rows(
            db, sid=sid, template_id="tpl-guard-int", scene_id="HALL", scene_label="Hall"
        )
        db.add(
            WorldEntity(
                id="LOCKED_RELIC",
                template_id="tpl-guard-int",
                session_id=sid,
                entity_type="OBJECT",
                name="Locked Relic",
                description="A locked relic.",
                item_type="TOOL",
                is_portable=True,
                current_scene_id="HALL",
                metadata_json={
                    "locked": True,
                    ACTION_GUARDS_KEY: {
                        "pickup": {"expression": "False", "fail_message": "Guard msg."}
                    },
                },
            )
        )
        db.add(
            WorldEntity(
                id="HEAVY_IDOL",
                template_id="tpl-guard-int",
                session_id=sid,
                entity_type="OBJECT",
                name="Heavy Idol",
                description="A heavy idol.",
                item_type="TOOL",
                is_portable=True,
                current_scene_id="HALL",
                metadata_json={
                    "locked": False,
                    ACTION_GUARDS_KEY: {
                        "pickup": {"expression": "False", "fail_message": "Too cursed."}
                    },
                },
            )
        )
        await db.commit()

        mgr = _stub_manager(avatar=avatar, state=state, db=db)
        ti = TurnInteractionsManager(mgr)
        mgr.interactions = ti
        mgr._persist_avatar_inventory = AsyncMock()
        mgr._is_item_take_locked = lambda ent: bool((ent.metadata_json or {}).get("locked"))
        mgr._find_scene_npc_by_hint = AsyncMock(return_value=None)
        mgr._build_prompt_suggestions_payload = lambda: {}
        mgr._build_terminal_flags_payload = lambda: {}

        def _system_text(sse_chunks: list[str]) -> str:
            return "\n".join(c for c in sse_chunks if c.startswith("event: system"))

        # Take-lock runs BEFORE pickup guard
        locked_events = _system_text(
            [
                e
                async for e in ti._handle_slash(
                    "/take_direct LOCKED_RELIC", "[TRIGGER_TAKE_DIRECT] LOCKED_RELIC"
                )
            ]
        )
        assert "locked" in locked_events.lower()
        assert "Guard msg." not in locked_events

        # Unlocked item hits pickup guard
        cursed_events = _system_text(
            [
                e
                async for e in ti._handle_slash(
                    "/take_direct HEAVY_IDOL", "[TRIGGER_TAKE_DIRECT] HEAVY_IDOL"
                )
            ]
        )
        assert "Too cursed." in cursed_events
        assert avatar.inventory == []

        # Drop guard blocks dropping
        bound = {
            "id": "BOUND_KEY",
            "name": "Bound Key",
            "item_type": "KEY",
            "metadata_json": {
                ACTION_GUARDS_KEY: {
                    "drop": {"expression": "False", "fail_message": "Clings to your hand."}
                }
            },
        }
        avatar.inventory = [bound]
        drop_events = _system_text(
            [e async for e in ti._handle_slash("/drop Bound Key", "[TRIGGER_DROP] Bound Key")]
        )
        assert "Clings to your hand." in drop_events
        assert len(avatar.inventory) == 1

        # Quest item check runs BEFORE transfer guard on /give_items
        quest_and_guard = {
            "id": "ROYAL_SEAL",
            "name": "Royal Seal",
            "item_type": "TOOL",
            "metadata_json": {
                "quest_item": True,
                ACTION_GUARDS_KEY: {
                    "transfer": {"expression": "False", "fail_message": "Guard transfer."}
                },
            },
        }
        npc = WorldEntity(
            id="MAYOR",
            template_id="tpl-guard-int",
            session_id=sid,
            entity_type="NPC",
            name="Mayor",
            description="The town mayor.",
            current_scene_id="HALL",
            metadata_json={},
        )
        db.add(npc)
        db.add(
            WorldEntity(
                id="ROYAL_SEAL",
                template_id="tpl-guard-int",
                session_id=sid,
                entity_type="OBJECT",
                name="Royal Seal",
                description="A royal seal.",
                item_type="TOOL",
                current_scene_id="HALL",
                is_in_inventory=True,
                metadata_json=quest_and_guard["metadata_json"],
            )
        )
        await db.commit()
        avatar.inventory = [quest_and_guard]
        mgr._find_scene_npc_by_hint = AsyncMock(return_value=npc)
        mgr._is_npc_defeated = lambda _npc: False
        give_out = await give_items_to_npc(mgr, "MAYOR | Royal Seal")
        text_joined = " ".join(t for _, t in give_out.events)
        assert "quest" in text_joined.lower()
        assert "Guard transfer." not in text_joined


async def test_companion_loadout_transfer_and_recruit_guards(auth_client, setup_test_db) -> None:
    async with TestSessionLocal() as db:
        sid = "sess-guard-comp"
        states: dict = {}
        store_party(states, PartyState(active_id="ALLY", recruited=["ALLY"]))
        states["ALLY"] = {
            "inventory": ["COMP_RING", "NEW_RING"],
            "equipment": {"Ring_1": "COMP_RING"},
        }
        token = {
            "id": "TOKEN",
            "name": "Guild Token",
            "item_type": "KEY",
            "metadata_json": {
                ACTION_GUARDS_KEY: {
                    "transfer": {"expression": "False", "fail_message": "Token refuses to leave."}
                }
            },
        }
        _user, state, avatar = await _add_session_rows(
            db,
            sid=sid,
            template_id="tpl-guard-comp",
            scene_id="CAMP",
            scene_label="Camp",
            inventory=[token],
            entity_states=states,
        )
        db.add(
            WorldEntity(
                id="ALLY",
                template_id="tpl-guard-comp",
                session_id=sid,
                entity_type="NPC",
                name="Bram",
                description="A loyal ally.",
                npc_type="HUMANOID",
                current_scene_id="CAMP",
                metadata_json={"companion": {"recruit_mode": "ITEM", "recruit_item_id": "TOKEN"}},
            )
        )
        db.add(
            WorldEntity(
                id="COMP_RING",
                template_id="tpl-guard-comp",
                session_id=sid,
                entity_type="OBJECT",
                name="Cursed Band",
                description="A cursed ring.",
                item_type="WEARABLE",
                wearable_slots=["Ring_1"],
                current_scene_id="CAMP",
                is_in_inventory=False,
                metadata_json={
                    ACTION_GUARDS_KEY: {
                        "unequip": {"expression": "False", "fail_message": "Welded on."}
                    }
                },
            )
        )
        db.add(
            WorldEntity(
                id="NEW_RING",
                template_id="tpl-guard-comp",
                session_id=sid,
                entity_type="OBJECT",
                name="Silver Band",
                description="A silver ring.",
                item_type="WEARABLE",
                wearable_slots=["Ring_1"],
                current_scene_id="CAMP",
                is_in_inventory=False,
                metadata_json={},
            )
        )
        await db.commit()

        mgr = _stub_manager(avatar=avatar, state=state, db=db)
        mgr._find_scene_npc_by_hint = AsyncMock(
            return_value=(await db.execute(select(WorldEntity).where(WorldEntity.id == "ALLY")))
            .scalars()
            .first()
        )
        mgr._is_npc_defeated = lambda _npc: False

        # Companion unequip & replacement both blocked by old ring's unequip guard
        un_ev = await unequip_companion(mgr, "Ring_1")
        assert any("Welded on." in t for _, t in un_ev)
        eq_ev = await equip_companion(mgr, "Silver Band | Ring_1")
        assert any("Welded on." in t for _, t in eq_ev)

        # Companion give blocked by transfer guard
        give_ev = await transfer_companion_items(mgr, "give", "Guild Token")
        assert any("Token refuses to leave." in t for _, t in give_ev)

        # Recruit with item blocked by transfer guard (both direct and command)
        npc = await mgr._find_scene_npc_by_hint("ALLY")
        state.entity_states = {}
        rec_direct = await recruit_with_item(mgr, npc, "TOKEN")
        assert any("Token refuses to leave." in t for _, t in rec_direct.events)
        rec_cmd = await recruit_companion_command(mgr, "ALLY | TOKEN")
        assert any("Token refuses to leave." in t for _, t in rec_cmd.events)


# ── Readable REST endpoint ───────────────────────────────────────────────────


async def test_text_log_read_endpoint_returns_403_when_use_guard_blocks(
    auth_client, setup_test_db
) -> None:
    async with TestSessionLocal() as db:
        sid = "sess-guard-read"
        user, _state, _avatar = await _add_session_rows(
            db, sid=sid, template_id="tpl-guard-read", scene_id="STUDY", scene_label="Study"
        )
        db.add(
            WorldEntity(
                id="CURSED_TOME",
                template_id="tpl-guard-read",
                session_id=sid,
                entity_type="OBJECT",
                name="Cursed Tome",
                description="A cursed book.",
                item_type="READABLE",
                current_scene_id="STUDY",
                metadata_json={
                    "readable_text": "Secrets.",
                    ACTION_GUARDS_KEY: {
                        "use": {
                            "expression": "False",
                            "fail_message": "The pages burn your fingers.",
                        }
                    },
                },
            )
        )
        await db.commit()

        with pytest.raises(HTTPException) as exc:
            await mark_text_log_read(sid, "CURSED_TOME", db=db, current_user=user)
        assert exc.value.status_code == 403
        assert "burn your fingers" in str(exc.value.detail)


# ── Pass 1.5 guardrail ───────────────────────────────────────────────────────


async def test_pass_15_guardrail_reverts_blocked_gm_mutations(auth_client, setup_test_db) -> None:
    async with TestSessionLocal() as db:
        sid = "sess-guard-p15"
        _user, state, avatar = await _add_session_rows(
            db,
            sid=sid,
            template_id="tpl-guard-p15",
            scene_id="ROOM",
            inventory=[{"id": "CURSED_AMULET", "name": "Cursed Amulet", "item_type": "WEARABLE"}],
            equipment={
                "Neck": {"id": "CURSED_AMULET", "name": "Cursed Amulet", "item_type": "WEARABLE"}
            },
        )
        sealed = WorldEntity(
            id="SEALED_BOX",
            template_id="tpl-guard-p15",
            session_id=sid,
            entity_type="OBJECT",
            name="Sealed Box",
            description="A sealed box.",
            item_type="TOOL",
            current_scene_id="ROOM",
            is_in_inventory=False,
            metadata_json={
                ACTION_GUARDS_KEY: {
                    "pickup": {"expression": "False", "fail_message": "Stays glued."}
                }
            },
        )
        cursed = WorldEntity(
            id="CURSED_AMULET",
            template_id="tpl-guard-p15",
            session_id=sid,
            entity_type="OBJECT",
            name="Cursed Amulet",
            description="A cursed amulet.",
            item_type="WEARABLE",
            current_scene_id="ROOM",
            is_in_inventory=True,
            metadata_json={
                ACTION_GUARDS_KEY: {
                    "unequip": {"expression": "False", "fail_message": "Cannot remove amulet."},
                    "drop": {"expression": "False", "fail_message": "Cannot drop amulet."},
                    "transfer": {"expression": "False", "fail_message": "Cannot give amulet."},
                }
            },
        )
        db.add_all([sealed, cursed])
        await db.commit()

        mgr = _stub_manager(avatar=avatar, state=state, db=db)
        guard = TurnGuardrailsManager(mgr)
        event = GameEvent(
            given_items=[ItemHandover(item_id="CURSED_AMULET", npc_id="MAYOR")],
            new_inventory_items=[
                InventoryItem(id="SEALED_BOX", name="Sealed Box", description="Box")
            ],
            removed_inventory_item_ids=["CURSED_AMULET"],
            moved_entities=[
                EntityMovement(entity_id="SEALED_BOX", to_scene_id=INVENTORY_SCENE_ID),
                EntityMovement(entity_id="CURSED_AMULET", to_scene_id="ROOM"),
            ],
        )
        violations = await guard._enforce_item_action_guards(event)
        assert event.given_items == []
        assert event.new_inventory_items == []
        assert event.removed_inventory_item_ids == []
        assert event.moved_entities == []
        assert any("Cannot give amulet." in v for v in violations)
        assert any("Stays glued." in v for v in violations)
        assert any("Cannot remove amulet." in v for v in violations)


# ── Propagation: schema, blueprint, export/import, editor, validator ─────────


def test_world_schema_blueprint_and_export_round_trip() -> None:
    schema_obj = WorldObjectSchema(
        id="IRON_CUFFS",
        name="Iron Cuffs",
        item_type="WEARABLE",
        description="Heavy iron cuffs.",
        start_scene_id="CELL",
        is_hidden=False,
        is_portable=True,
        spatial_position="on the bunk",
        wearable_slots=["Hands"],
        action_guards=[
            {"action": "unequip", "expression": "tw.flags.get('KEY')", "fail_message": "Locked."}
        ],
    )
    meta = object_metadata(schema_obj.model_dump(), {k: None for k in EFFECT_KEYS})
    assert meta[ACTION_GUARDS_KEY]["unequip"] == {
        "expression": "tw.flags.get('KEY')",
        "fail_message": "Locked.",
    }

    # Blueprint round-trip (also checks docs example pattern)
    bp = """
[Scene: CELL] Cell
A cold cell.

[Item: IRON_HANDCUFFS] Iron Handcuffs
type: WEARABLE
in: CELL
slots: Hands
states: LOCKED=Locked, UNLOCKED=Unlocked
initial: LOCKED
transition: LOCKED -> UNLOCKED | item: SHACKLE_KEY | fail: The cuffs are locked tight.
action_guard: unequip | tw.switches.get('IRON_HANDCUFFS') == 'UNLOCKED' | fail: You cannot slip the locked handcuffs off.
action_guard: drop | not tw.player.has_equipped('IRON_HANDCUFFS') | fail: Unlock and remove the handcuffs first.
"""
    blueprint, _missing = analyze_blueprint(bp)
    assert blueprint.errors == []
    manifest = {
        "adventure": {},
        "scenes": [{"id": "CELL"}],
        "npcs": [],
        "objects": [{"id": "IRON_HANDCUFFS"}],
        "exits": [],
    }
    apply_blueprint(manifest, blueprint)
    obj = next(o for o in manifest["objects"] if o["id"] == "IRON_HANDCUFFS")
    bp_guards = normalize_action_guards(obj[ACTION_GUARDS_KEY])
    assert "unequip" in bp_guards
    assert "drop" in bp_guards

    # Exporter lifts metadata_json.action_guards and omits on CONSTRUCTABLE
    exported = {
        "id": "IRON_HANDCUFFS",
        "item_type": "WEARABLE",
        "metadata_json": {ACTION_GUARDS_KEY: dict(meta[ACTION_GUARDS_KEY])},
    }
    _normalize_exported_object_metadata(exported)
    assert exported[ACTION_GUARDS_KEY]["unequip"]["expression"] == "tw.flags.get('KEY')"

    recipe_exported = {
        "id": "RECIPE",
        "item_type": "CONSTRUCTABLE",
        "metadata_json": {ACTION_GUARDS_KEY: {"pickup": {"expression": "False"}}},
    }
    _normalize_exported_object_metadata(recipe_exported)
    assert ACTION_GUARDS_KEY not in recipe_exported


def test_script_validator_catches_invalid_action_guard_syntax() -> None:
    findings = check_scripts_and_guards(
        {
            "adventure": {},
            "scenes": [{"id": "ROOM", "label": "Room"}],
            "npcs": [],
            "objects": [
                {
                    "id": "BAD_ITEM",
                    "name": "Bad Item",
                    "item_type": "TOOL",
                    "metadata_json": {ACTION_GUARDS_KEY: {"use": {"expression": "if (broken:"}}},
                }
            ],
            "scripts": [],
        }
    )
    assert any("BAD_ITEM" in f.message or "action_guard" in f.message.lower() for f in findings)


def test_scripts_bypass_action_guards() -> None:
    guarded_item = {
        "id": "CURSED_RING",
        "name": "Cursed Ring",
        "item_type": "WEARABLE",
        "metadata_json": {ACTION_GUARDS_KEY: {"drop": {"expression": "False"}}},
    }
    ctx = _ctx(
        inventory=[guarded_item],
        entities={
            "CURSED_RING": {
                **guarded_item,
                "entity_type": "OBJECT",
                "is_in_inventory": True,
                "current_scene_id": None,
            }
        },
    )
    assert ctx.player.drop_item("CURSED_RING", "ROOM") is True
    assert not ctx.player.has_item("CURSED_RING")


async def test_editor_create_and_update_validate_action_guards(auth_client, setup_test_db) -> None:
    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).limit(1))).scalars().first()
        db.add(AdventureTemplate(id="tpl-ed-guard", title="Ed Guard", owner_id=user.id))
        db.add(
            WorldScene(id="HALL", template_id="tpl-ed-guard", label="Hall", description="Bright.")
        )
        await db.commit()

        # Invalid syntax rejected with HTTP 400 on create
        with pytest.raises(HTTPException) as exc:
            await create_template_entity(
                db,
                "tpl-ed-guard",
                EntityCreateRequest(
                    entity_type="OBJECT",
                    entity_id="BAD_GUARD",
                    name="Bad Guard",
                    description="A bad guard item.",
                    item_type="TOOL",
                    scene_id="HALL",
                    action_guards={"use": {"expression": "def nope(:"}},
                ),
            )
        assert exc.value.status_code == 400

        # Valid create stores guards
        created = await create_template_entity(
            db,
            "tpl-ed-guard",
            EntityCreateRequest(
                entity_type="OBJECT",
                entity_id="GOOD_GUARD",
                name="Good Guard",
                description="A good guard item.",
                item_type="TOOL",
                scene_id="HALL",
                action_guards={
                    "use": {"expression": "tw.flags.get('OK')", "fail_message": "Wait."}
                },
            ),
        )
        assert created.id == "GOOD_GUARD"
        ent = (
            (await db.execute(select(WorldEntity).where(WorldEntity.id == "GOOD_GUARD")))
            .scalars()
            .first()
        )
        assert ent.metadata_json[ACTION_GUARDS_KEY]["use"]["fail_message"] == "Wait."

        # Update with invalid syntax rejected with HTTP 400
        with pytest.raises(HTTPException) as exc2:
            await update_item(
                db,
                "tpl-ed-guard",
                AsyncMock(),
                ent,
                EntityUpdateRequest(
                    target_type="object",
                    target_id="GOOD_GUARD",
                    action_guards={"drop": {"expression": "x =="}},
                ),
            )
        assert exc2.value.status_code == 400

        # Update with empty dict clears guards
        await update_item(
            db,
            "tpl-ed-guard",
            AsyncMock(),
            ent,
            EntityUpdateRequest(
                target_type="object",
                target_id="GOOD_GUARD",
                action_guards={},
            ),
        )
        assert ACTION_GUARDS_KEY not in ent.metadata_json
