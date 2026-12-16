"""Tests for Phase 4 declarative consumable triggers, scripting APIs, and editor route sync."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from httpx import AsyncClient
from sqlalchemy import select

from backend.engine.rules.game_clock import apply_clock_ops, read_clock
from backend.engine.rules.status_effect_runtime import build_status_catalog, remove_status_effect
from backend.engine.scripting.context import GameContext, ScriptChangeset
from backend.engine.scripting.runner import ScriptRunner
from backend.engine.sessions.session_adventure import SESSION_MANIFEST_SNAPSHOT_KEY
from backend.engine.turn.consumable_flow import execute_protagonist_consume
from backend.engine.turn.game_clock_flow import run_due_time_events
from backend.engine.turn.status_effect_flow import apply_script_status_changeset
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from tests.conftest import TestSessionLocal

POISON_DEF = {
    "id": "POISONED",
    "name": "Poisoned",
    "category": "poison",
    "duration_ticks": 30,
    "tick_interval_ticks": 5,
    "tick_mode": "time_ticks",
    "stacking": "stack",
    "max_stacks": 3,
    "on_apply_effects": {"stamina": -5},
    "tick_effects": {"hp": -4},
    "cure_tags": ["antidote"],
    "on_apply_script": "tw.vars.set('applied_poison', effect['stacks'])",
    "on_cure_script": "tw.vars.set('cured_poison', effect['id'])",
}

HUNGRY_DEF = {
    "id": "HUNGRY",
    "name": "Hungry",
    "category": "need",
    "tick_interval_ticks": 10,
    "tick_mode": "time_ticks",
    "tick_effects": {"stamina": -3},
    "cure_tags": ["food"],
}


def _make_turn_manager(status_defs: list[dict], *, inventory: list[dict] | None = None):
    state = SimpleNamespace(
        session_id="sess-p4",
        in_game_time=0,
        time_system="calendar",
        time_config={},
        current_scene_id="SCENE_1",
        active_sequence_id=None,
        is_debug_enabled=False,
        entity_states={
            SESSION_MANIFEST_SNAPSHOT_KEY: {"adventure": {"status_effects": status_defs}},
            "BRAM": {
                "id": "BRAM",
                "name": "Bram",
                "entity_type": "NPC",
                "hp": 40,
                "max_hp": 60,
                "stamina": 30,
                "max_stamina": 50,
                "mana": 10,
                "max_mana": 40,
                "status_effects": [],
                "inventory": [],
            },
        },
    )
    adventure = SimpleNamespace(
        id="adv-p4",
        time_system="calendar",
        time_config={},
        time_per_turn=5,
        status_effects=status_defs,
    )
    avatar = SimpleNamespace(
        name="Aldric",
        hp=100,
        max_hp=100,
        stamina=100,
        max_stamina=100,
        mana=100,
        max_mana=100,
        stats={"on_status_change_script": "tw.vars.set('status_changed', True)"},
        inventory=list(inventory or []),
        status_effects=[],
    )
    runner = ScriptRunner([])
    saved_msgs: list[tuple[str, str]] = []

    async def _save_chat(role: str, content: str) -> None:
        saved_msgs.append((role, content))

    async def _build_ctx() -> GameContext:
        return GameContext(
            avatar_data={
                "name": avatar.name,
                "hp": avatar.hp,
                "max_hp": avatar.max_hp,
                "mana": avatar.mana,
                "max_mana": avatar.max_mana,
                "stamina": avatar.stamina,
                "max_stamina": avatar.max_stamina,
                "status_effects": list(avatar.status_effects or []),
            },
            current_scene_id="SCENE_1",
            entities={
                "BRAM": dict(state.entity_states["BRAM"]),
                "TPL_TOXIC_BREW": {
                    "id": "TPL_TOXIC_BREW",
                    "name": "Toxic Brew",
                    "entity_type": "OBJECT",
                    "item_type": "CONSUMABLE",
                    "metadata_json": {
                        "hp_change": -5,
                        "apply_status_effects": [{"effect_id": "POISONED", "stacks": 1}],
                        "on_consume_text": "Bram winces at the bitter brew.",
                    },
                },
            },
            in_game_time=state.in_game_time,
            clock=read_clock(state.entity_states),
            status_catalog=build_status_catalog(status_defs),
        )

    async def _apply_cs(changeset: ScriptChangeset) -> list[str]:
        states = dict(state.entity_states or {})
        new_ticks, _ = apply_clock_ops(int(state.in_game_time or 0), states, changeset.clock_ops)
        state.in_game_time = new_ticks
        for upd in changeset.entity_updates:
            eid = upd["entity_id"]
            st = dict(states.get(eid, {}))
            for k, v in upd.items():
                if k != "entity_id":
                    st[k] = v
            states[eid] = st
        state.entity_states = states
        for k, v in changeset.var_updates.items():
            vd = dict(states.get("__vars__", {}))
            vd[k] = v
            states["__vars__"] = vd
        mgr_ref.pending_msgs = []
        if (
            changeset.player_status_effect_ops
            or changeset.player_status_effects_add
            or changeset.player_status_effects_remove
            or changeset.pending_status_hooks
        ):
            mgr_ref.pending_msgs = await apply_script_status_changeset(mgr_ref, changeset)
        return [str(m) for m in changeset.ordered_messages] + [str(m) for m in mgr_ref.pending_msgs]

    async def _inline_script(code: str, trigger: str, owner: str) -> list[str]:
        ctx = await _build_ctx()
        runner.run_script({"id": trigger, "trigger": trigger, "code": code}, ctx)
        vd = dict(state.entity_states.get("__vars__", {}))
        vd.update(ctx.changeset.var_updates)
        state.entity_states["__vars__"] = vd
        return [f"{owner}:{trigger}"]

    mgr_ref = SimpleNamespace(
        state=state,
        adventure=adventure,
        avatar=avatar,
        saved_msgs=saved_msgs,
        _get_script_runner=lambda: runner,
        _build_script_context=_build_ctx,
        _apply_script_changeset=_apply_cs,
        _save_chat_message=_save_chat,
        _execute_inline_script=_inline_script,
    )
    return mgr_ref


def test_end_to_end_consume_poison_ticks_then_antidote_cures() -> None:
    toxic_vial = {
        "id": "TPL_TOXIC_VIAL",
        "name": "Toxic Vial",
        "item_type": "CONSUMABLE",
        "hp_change": -5,
        "apply_status_effects": [
            {"effect_id": "POISONED", "stacks": 1, "duration_ticks": 25, "chance": 1.0}
        ],
        "on_consume_text": "You grimace as green venom burns down your throat.",
        "on_consume_script": "tw.vars.set('consumed_item', item['id'])",
    }
    antidote = {
        "id": "TPL_ANTIDOTE",
        "name": "Emerald Antidote",
        "item_type": "CONSUMABLE",
        "hp_change": 10,
        "cure_status_effects": [],
        "cure_categories": ["poison"],
        "cure_tags": ["antidote"],
        "on_consume_text": "Warmth neutralizes the venom.",
    }
    mgr = _make_turn_manager([POISON_DEF, HUNGRY_DEF], inventory=[toxic_vial, antidote])

    # 1. Drink poison potion -> -5 HP, -5 Stamina (on_apply_effects), applied POISONED, scripts run
    res1 = asyncio.run(execute_protagonist_consume(mgr, "Toxic Vial"))
    assert res1["found"] is True
    assert mgr.avatar.hp == 95
    assert mgr.avatar.stamina == 95
    assert len(mgr.avatar.inventory) == 1
    assert mgr.avatar.status_effects[0]["effect_id"] == "POISONED"
    assert mgr.avatar.status_effects[0]["expires_at_tick"] == 25
    assert mgr.state.entity_states["__vars__"]["applied_poison"] == 1
    assert mgr.state.entity_states["__vars__"]["consumed_item"] == "TPL_TOXIC_VIAL"
    assert mgr.state.entity_states["__vars__"]["status_changed"] is True

    # 2. Clock advances +10 ticks -> 2 poison ticks (-8 HP)
    mgr.state.in_game_time = 10
    asyncio.run(run_due_time_events(mgr))
    assert mgr.avatar.hp == 87

    # 3. Drink Emerald Antidote -> +10 HP, clears POISONED by category/tag, runs on_cure_script
    res2 = asyncio.run(execute_protagonist_consume(mgr, "Emerald Antidote"))
    assert res2["found"] is True
    assert mgr.avatar.hp == 97
    assert mgr.avatar.inventory == []
    assert mgr.avatar.status_effects == []
    assert mgr.state.entity_states["__vars__"]["cured_poison"] == "POISONED"
    assert "Cured: Poisoned." in res2["message"]


def test_consumable_chance_filtering_deterministic() -> None:
    unlucky_stew = {
        "id": "TPL_STEW",
        "name": "Questionable Stew",
        "item_type": "CONSUMABLE",
        "stamina_change": 15,
        "apply_status_effects": [{"effect_id": "POISONED", "chance": 0.25}],
    }
    mgr = _make_turn_manager([POISON_DEF], inventory=[dict(unlucky_stew), dict(unlucky_stew)])

    high_roll = SimpleNamespace(random=lambda: 0.9)
    asyncio.run(execute_protagonist_consume(mgr, "Questionable Stew", rng=high_roll))
    assert mgr.avatar.status_effects == []

    low_roll = SimpleNamespace(random=lambda: 0.1)
    asyncio.run(execute_protagonist_consume(mgr, "Questionable Stew", rng=low_roll))
    assert (
        len(mgr.avatar.status_effects) == 1
        and mgr.avatar.status_effects[0]["effect_id"] == "POISONED"
    )


def test_player_and_npc_status_and_vital_sandbox_apis() -> None:
    catalog = build_status_catalog([POISON_DEF, HUNGRY_DEF])
    ctx = GameContext(
        avatar_data={
            "name": "Hero",
            "hp": 80,
            "max_hp": 100,
            "mana": 30,
            "max_mana": 50,
            "stamina": 40,
            "max_stamina": 60,
            "status_effects": [],
        },
        current_scene_id="TOWN",
        in_game_time=10,
        status_catalog=catalog,
        entities={
            "BRAM": {
                "id": "BRAM",
                "name": "Bram",
                "entity_type": "NPC",
                "current_scene_id": "TOWN",
                "hp": 50,
                "max_hp": 50,
                "mana": 10,
                "max_mana": 30,
                "stamina": 20,
                "max_stamina": 40,
                "status_effects": [],
                "inventory": [{"id": "BREW", "name": "Toxic Brew"}],
            },
            "BREW": {
                "id": "BREW",
                "name": "Toxic Brew",
                "entity_type": "OBJECT",
                "item_type": "CONSUMABLE",
                "hp_change": -10,
                "apply_status_effects": [{"effect_id": "POISONED", "stacks": 1}],
                "on_consume_text": "Bram coughs.",
            },
        },
    )

    code = """
new_mana = tw.player.modify_mana(40)
new_stam = tw.player.modify_stamina(-99)
ok1 = tw.player.add_status_effect("POISONED", duration_ticks=20, stacks=2)
ok2 = tw.player.add_status_effect("Blessed")  # ad-hoc fallback
has_p = tw.player.has_status_effect("Poisoned")
snapshot = tw.player.status_effects
cleared = tw.player.clear_status_effects(tag="antidote")
has_after = tw.player.has_status_effect("POISONED")
has_blessed = tw.player.has_status_effect("Blessed")

npc_m = tw.npcs.modify_mana("BRAM", 50)
npc_s = tw.npcs.modify_stamina("BRAM", -5)
npc = tw.npcs.get("BRAM")
res = npc.consume("BREW")
npc_has_poison = npc.has_status_effect("POISONED")
npc_effects = npc.status_effects
npc_cured = npc.remove_status_effect("POISONED")
"""
    scope = {"tw": ctx}
    ScriptRunner([]).execute_code(code, scope, script_id="test_p4_api")

    assert scope["new_mana"] == 50  # clamped to max_mana=50
    assert scope["new_stam"] == 0  # clamped to 0
    assert ctx.player.mana == 50 and ctx.player.stamina == 0
    assert scope["ok1"] is True and scope["ok2"] is True
    assert scope["has_p"] is True
    assert len(scope["snapshot"]) == 2
    assert scope["snapshot"][0]["stacks"] == 2
    assert scope["snapshot"][0]["remaining_ticks"] == 20
    assert scope["cleared"] == 1
    assert scope["has_after"] is False and scope["has_blessed"] is True

    assert scope["npc_m"] == 30 and scope["npc_s"] == 15
    assert scope["res"] == {"hp": -10}
    assert scope["npc_has_poison"] is True
    assert len(scope["npc_effects"]) == 1 and scope["npc_effects"][0]["effect_id"] == "POISONED"
    assert scope["npc_cured"] is True
    assert not ctx.npcs.get("BRAM").has_status_effect("POISONED")
    assert any("Bram coughs." in m for m in ctx.changeset.system_messages)
    assert any(h["name"] == "status:POISONED:on_apply" for h in ctx.changeset.pending_status_hooks)
    assert any(h["name"] == "status:POISONED:on_cure" for h in ctx.changeset.pending_status_hooks)

    # Also verify turn-side replay applies player ops cleanly via remove_status_effect
    cur, _, _ = remove_status_effect(scope["snapshot"], "Blessed")
    assert len(cur) == 1


async def test_patch_adventure_normalizes_status_effects(
    auth_client: AsyncClient, setup_test_db
) -> None:
    async with TestSessionLocal() as db:
        user = (
            (await db.execute(select(User).where(User.username == "test_user"))).scalars().first()
        )
        assert user is not None
        adv = AdventureTemplate(
            title="Status Editor Test",
            owner_id=user.id,
            status_effects=[],
            sequences=[],
            quests=[],
            awards=[],
        )
        db.add(adv)
        await db.commit()
        adv_id = adv.id

    resp = await auth_client.patch(
        f"/api/adventures/{adv_id}",
        json={
            "status_effects": [
                {
                    "id": "venom-burn",
                    "name": "Venom Burn",
                    "category": "POISON",
                    "tick_interval_ticks": 5,
                    "tick_effects": {"hp": -4},
                    "cure_tags": ["Antidote", "herbal"],
                }
            ]
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["status_effects"]) == 1
    assert body["status_effects"][0]["id"] == "VENOM_BURN"
    assert body["status_effects"][0]["cure_tags"] == ["antidote", "herbal"]
