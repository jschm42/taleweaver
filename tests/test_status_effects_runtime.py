"""Runtime tests for Phase 3 status-effect execution, clock integration, and UI/GM formatting."""

from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace

import pytest

from backend.engine.rules.game_clock import (
    apply_clock_ops,
    read_clock,
    write_clock,
)
from backend.engine.rules.rule_engine import ProtagonistDownError, RuleEngine
from backend.engine.rules.stat_aggregator import calculate_total_stats
from backend.engine.rules.status_effect_presenter import (
    enrich_status_effects_for_ui,
    status_effects_prompt_block,
)
from backend.engine.rules.status_effect_runtime import (
    apply_status_effect,
    build_status_catalog,
    clear_status_effects,
    remove_status_effect,
)
from backend.engine.rules.status_effect_stepper import (
    step_due_time_status_effects,
)
from backend.engine.scripting.context import GameContext, ScriptChangeset
from backend.engine.scripting.runner import ScriptRunner
from backend.engine.sessions.session_adventure import SESSION_MANIFEST_SNAPSHOT_KEY
from backend.engine.turn.game_clock_flow import run_due_time_events, tick_after_narration
from backend.engine.turn.turn_pass_flow import advance_in_game_turn

POISON_DEF = {
    "id": "POISONED",
    "name": "Poisoned",
    "description": "Venom courses through your veins.",
    "category": "poison",
    "duration_ticks": 30,
    "tick_interval_ticks": 5,
    "tick_mode": "time_ticks",
    "stacking": "stack",
    "max_stacks": 3,
    "tick_effects": {"hp": -4},
    "stat_modifiers": {"strength": -2},
    "cure_tags": ["antidote"],
    "gm_narration_hint": "Pale skin and trembling hands.",
}

REGEN_DEF = {
    "id": "REGENERATING",
    "name": "Regenerating",
    "category": "buff",
    "duration_ticks": None,
    "tick_interval_ticks": 5,
    "max_ticks": 3,
    "tick_mode": "time_ticks",
    "stacking": "refresh",
    "max_stacks": 1,
    "tick_effects": {"hp": 5},
    "stat_modifiers": {"armor_class": 2},
}

BLEED_TURNS_DEF = {
    "id": "BLEEDING_TURNS",
    "name": "Deep Cut",
    "category": "ailment",
    "duration_ticks": 3,
    "tick_interval_ticks": 1,
    "max_ticks": 2,
    "tick_mode": "turns",
    "stacking": "ignore",
    "max_stacks": 1,
    "tick_effects": {"hp": -3},
}

DICE_CURSE_DEF = {
    "id": "CURSE_BURN",
    "name": "Hex Burn",
    "category": "curse",
    "duration_ticks": 10,
    "tick_interval_ticks": 5,
    "tick_mode": "time_ticks",
    "tick_effects": {"hp": "-1d4", "mana": -2},
}


def _make_manager(
    status_defs: list[dict],
    *,
    hp: int = 100,
    status_effects: list | None = None,
    init_script: str = "",
    prot_stats: dict | None = None,
    time_config: dict | None = None,
) -> SimpleNamespace:
    state = SimpleNamespace(
        session_id="sess-1",
        in_game_time=0,
        time_system="calendar",
        time_config=time_config or {},
        current_scene_id="SCENE_1",
        active_sequence_id=None,
        is_debug_enabled=False,
        entity_states={
            SESSION_MANIFEST_SNAPSHOT_KEY: {"adventure": {"status_effects": status_defs}}
        },
    )
    adventure = SimpleNamespace(
        id="adv-1",
        time_system="calendar",
        time_config=time_config or {},
        time_per_turn=5,
        status_effects=status_defs,
    )
    avatar = SimpleNamespace(
        name="Aldric",
        hp=hp,
        max_hp=100,
        stamina=100,
        max_stamina=100,
        mana=100,
        max_mana=100,
        strength=12,
        dexterity=10,
        intelligence=10,
        wisdom=10,
        charisma=10,
        armor_class=10,
        stats=prot_stats or {},
        equipment={},
        status_effects=list(status_effects or []),
    )
    runner = ScriptRunner([], init_script=init_script)
    messages_saved: list[tuple[str, str]] = []

    async def _save_chat(role: str, content: str) -> None:
        messages_saved.append((role, content))

    async def _build_ctx() -> GameContext:
        return GameContext(
            avatar_data={
                "hp": avatar.hp,
                "stamina": avatar.stamina,
                "mana": avatar.mana,
                "status_effects": list(avatar.status_effects or []),
            },
            current_scene_id="SCENE_1",
            in_game_time=state.in_game_time,
            clock=read_clock(state.entity_states),
        )

    async def _apply_cs(changeset: ScriptChangeset) -> list[str]:
        states = dict(state.entity_states or {})
        new_ticks, _clock_res = apply_clock_ops(
            int(state.in_game_time or 0), states, changeset.clock_ops
        )
        state.in_game_time = new_ticks
        state.entity_states = states
        if changeset.player_status_effects_remove:
            cur = list(avatar.status_effects or [])
            catalog = build_status_catalog(status_defs)
            for rem in changeset.player_status_effects_remove:
                cur, _, _ = remove_status_effect(cur, rem, catalog=catalog)
            avatar.status_effects = cur
        for k, v in changeset.var_updates.items():
            vars_dict = dict(states.get("__vars__", {}))
            vars_dict[k] = v
            states["__vars__"] = vars_dict
        return [str(m) for m in changeset.ordered_messages]

    async def _inline_script(code: str, trigger: str, owner: str) -> list[str]:
        ctx = await _build_ctx()
        runner.run_script({"id": trigger, "trigger": trigger, "code": code}, ctx)
        vars_dict = dict(state.entity_states.get("__vars__", {}))
        vars_dict.update(ctx.changeset.var_updates)
        state.entity_states["__vars__"] = vars_dict
        return [f"{owner}:{trigger}"]

    return SimpleNamespace(
        state=state,
        adventure=adventure,
        avatar=avatar,
        messages_saved=messages_saved,
        _get_script_runner=lambda: runner,
        _build_script_context=_build_ctx,
        _apply_script_changeset=_apply_cs,
        _save_chat_message=_save_chat,
        _execute_inline_script=_inline_script,
    )


def test_multi_tick_clock_and_signed_dice_effects() -> None:
    catalog = build_status_catalog([POISON_DEF, DICE_CURSE_DEF])
    avatar = SimpleNamespace(hp=100, stamina=100, mana=100, status_effects=[])
    avatar.status_effects, _ = apply_status_effect(
        avatar.status_effects, "POISONED", catalog=catalog, elapsed_ticks=0
    )
    avatar.status_effects, _ = apply_status_effect(
        avatar.status_effects, "CURSE_BURN", catalog=catalog, elapsed_ticks=0
    )

    res = step_due_time_status_effects(avatar, 10, catalog)

    assert len(res["tick_events"]) == 4  # Poison@5, Curse@5, Poison@10, Curse@10
    # 2 Poison ticks = -8 HP; 2 Curse ticks = -2*(1..4) HP and -4 Mana
    assert 84 <= avatar.hp <= 90
    assert avatar.mana == 96
    assert avatar.status_effects[0]["ticks_fired"] == 2
    assert avatar.status_effects[0]["next_tick_at"] == 15


def test_expiration_by_max_ticks_and_duration_fires_on_expire_script() -> None:
    regen = {
        **REGEN_DEF,
        "on_tick_script": "tw.vars.set('last_tick', effect['ticks_fired'])",
        "on_expire_script": "tw.vars.set('expired_id', effect['id'])",
    }
    catalog = build_status_catalog([regen])
    mgr = _make_manager([regen], hp=70)
    mgr.avatar.status_effects, _ = apply_status_effect(
        mgr.avatar.status_effects, "REGENERATING", catalog=catalog, elapsed_ticks=0
    )

    import asyncio

    # Advance across all 3 ticks (5, 10, 15) -> expires on tick 3
    mgr.state.in_game_time = 20
    asyncio.run(run_due_time_events(mgr))

    assert mgr.avatar.hp == 85  # +5 * 3 ticks
    assert mgr.avatar.status_effects == []
    assert mgr.state.entity_states["__vars__"]["last_tick"] == 3
    assert mgr.state.entity_states["__vars__"]["expired_id"] == "REGENERATING"


def test_chronological_interleaving_timer_cures_before_later_poison_tick() -> None:
    init_script = """
def cure_on_time(time_event):
    tw.player.remove_status_effect("POISONED")
    tw.vars.set("cured_at", time_event.get("at", time_event.get("elapsed_ticks")))
"""
    catalog = build_status_catalog([POISON_DEF])
    mgr = _make_manager([POISON_DEF], hp=100, init_script=init_script)
    mgr.avatar.status_effects, _ = apply_status_effect(
        mgr.avatar.status_effects, "POISONED", catalog=catalog, elapsed_ticks=0
    )
    states = mgr.state.entity_states
    clock = read_clock(states)
    clock["timers"] = [{"id": "cure_timer", "at": 10, "every": None, "handler": "cure_on_time"}]
    write_clock(states, clock)

    mgr.state.in_game_time = 20

    import asyncio

    asyncio.run(run_due_time_events(mgr))

    # Ticks at 5 and 10 fire BEFORE timer at 10; tick 15 & 20 NEVER fire!
    assert mgr.avatar.hp == 92
    assert mgr.avatar.status_effects == []
    assert mgr.state.entity_states["__vars__"]["cured_at"] == 10


def test_stacking_refresh_stack_and_ignore_modes() -> None:
    catalog = build_status_catalog([POISON_DEF, REGEN_DEF, BLEED_TURNS_DEF])
    effects: list = []

    # Stackable POISONED up to max_stacks=3
    effects, r1 = apply_status_effect(effects, "POISONED", catalog=catalog, elapsed_ticks=0)
    effects, r2 = apply_status_effect(effects, "POISONED", catalog=catalog, elapsed_ticks=5)
    effects, r3 = apply_status_effect(
        effects, "POISONED", catalog=catalog, elapsed_ticks=10, stacks=5
    )
    assert r1["stacks_added"] == 1 and r2["stacks_added"] == 1
    assert r3["entry"]["stacks"] == 3  # clamped to max_stacks=3

    # Refreshable REGENERATING resets expiry & ticks_fired
    effects, _ = apply_status_effect(effects, "REGENERATING", catalog=catalog, elapsed_ticks=0)
    effects[1]["ticks_fired"] = 2
    effects, ref = apply_status_effect(effects, "REGENERATING", catalog=catalog, elapsed_ticks=12)
    assert ref["applied"] is True and ref["entry"]["ticks_fired"] == 0

    # Ignore BLEEDING_TURNS leaves original untouched
    effects, _ = apply_status_effect(effects, "BLEEDING_TURNS", catalog=catalog, elapsed_ticks=0)
    effects, ign = apply_status_effect(effects, "BLEEDING_TURNS", catalog=catalog, elapsed_ticks=5)
    assert ign["applied"] is False


def test_turn_mode_ticks_and_pause_blocks_passive_turn_ticks() -> None:
    catalog = build_status_catalog([BLEED_TURNS_DEF, POISON_DEF])
    mgr = _make_manager([BLEED_TURNS_DEF, POISON_DEF], hp=100)
    mgr.avatar.status_effects, _ = apply_status_effect(
        mgr.avatar.status_effects, "BLEEDING_TURNS", catalog=catalog, elapsed_ticks=0
    )

    import asyncio

    async def _step_turn() -> list[str]:
        return [ev async for ev in advance_in_game_turn(mgr, mgr._get_script_runner())]

    # Active turn 1 -> -3 HP; turn 2 -> -3 HP and max_ticks=2 expires it
    asyncio.run(_step_turn())
    assert mgr.avatar.hp == 97
    assert len(mgr.avatar.status_effects) == 1

    # Pause blocks passive turn tick
    clock = read_clock(mgr.state.entity_states)
    clock["paused"] = True
    write_clock(mgr.state.entity_states, clock)
    asyncio.run(_step_turn())
    assert mgr.avatar.hp == 97

    # Unpause -> turn 2 ticks & expires
    clock["paused"] = False
    write_clock(mgr.state.entity_states, clock)
    asyncio.run(_step_turn())
    assert mgr.avatar.hp == 94
    assert mgr.avatar.status_effects == []


def test_paused_clock_blocks_narration_tick_but_explicit_advance_ticks() -> None:
    catalog = build_status_catalog([POISON_DEF])
    mgr = _make_manager([POISON_DEF], hp=100)
    mgr.avatar.status_effects, _ = apply_status_effect(
        mgr.avatar.status_effects, "POISONED", catalog=catalog, elapsed_ticks=0
    )
    clock = read_clock(mgr.state.entity_states)
    clock["paused"] = True
    write_clock(mgr.state.entity_states, clock)

    mgr.clock_tick_pending = True

    import asyncio

    async def _collect():
        return [ev async for ev in tick_after_narration(mgr)]

    asyncio.run(_collect())
    assert mgr.state.in_game_time == 0
    assert mgr.avatar.hp == 100

    # Explicit clock advance even while paused triggers due time ticks
    mgr.state.in_game_time = 10
    asyncio.run(run_due_time_events(mgr))
    assert mgr.avatar.hp == 92


def test_max_catchup_ticks_and_clamp_hp_to_1_on_travel() -> None:
    # Poison every 5 ticks, no expiry -> jumping +200 ticks would otherwise fire 40 ticks (-160 HP)
    infinite_poison = {**POISON_DEF, "duration_ticks": None}
    catalog = build_status_catalog([infinite_poison])
    avatar = SimpleNamespace(hp=30, max_hp=100, stamina=100, mana=100, status_effects=[])
    avatar.status_effects, _ = apply_status_effect(
        avatar.status_effects, "POISONED", catalog=catalog, elapsed_ticks=0
    )

    res = step_due_time_status_effects(
        avatar, 200, catalog, max_catchup_ticks=12, clamp_hp_to_1=True
    )

    assert len(res["tick_events"]) == 12
    assert avatar.hp == 1  # Protected against silent death on travel
    # Cursor fast-forwarded past 200 so next turn at 205 fires only 1 normal tick (not remaining catchup)
    assert avatar.status_effects[0]["next_tick_at"] == 205


def test_stat_modifiers_and_legacy_backcompat() -> None:
    catalog = build_status_catalog([POISON_DEF, REGEN_DEF])
    avatar = SimpleNamespace(
        strength=12,
        dexterity=10,
        intelligence=10,
        wisdom=10,
        charisma=10,
        armor_class=10,
        stats={},
        equipment={},
        status_effects=[],
    )
    avatar.status_effects, _ = apply_status_effect(
        avatar.status_effects, "POISONED", catalog=catalog, stacks=2, elapsed_ticks=0
    )
    avatar.status_effects, _ = apply_status_effect(
        avatar.status_effects, "REGENERATING", catalog=catalog, elapsed_ticks=0
    )
    # Also mix in legacy bare string without manifest def
    avatar.status_effects.append("Blessed")

    stats = calculate_total_stats(avatar, status_catalog=catalog)
    assert stats["strength"] == 8  # 12 + (-2 * 2)
    assert stats["armor_class"] == 12  # 10 + 2
    assert stats["intelligence"] == 12  # +2 from legacy Blessed


def test_protagonist_vital_triggers_and_down_error() -> None:
    lethal = {
        **POISON_DEF,
        "tick_effects": {"hp": -25},
        "max_ticks": 1,
    }
    catalog = build_status_catalog([lethal])
    mgr = _make_manager(
        [lethal],
        hp=20,
        prot_stats={
            "on_hp_change_script": "tw.vars.set('hp_trig', True)",
            "on_status_change_script": "tw.vars.set('st_trig', True)",
        },
    )
    mgr.avatar.status_effects, _ = apply_status_effect(
        mgr.avatar.status_effects, "POISONED", catalog=catalog, elapsed_ticks=0
    )
    mgr.state.in_game_time = 5

    import asyncio

    with pytest.raises(ProtagonistDownError):
        asyncio.run(run_due_time_events(mgr))

    assert mgr.avatar.hp == 0
    assert mgr.state.entity_states["__vars__"]["hp_trig"] is True
    assert mgr.state.entity_states["__vars__"]["st_trig"] is True


def test_npc_status_effects_tick_and_save_checkpoint_preserves_dicts() -> None:
    catalog = build_status_catalog([POISON_DEF])
    mgr = _make_manager([POISON_DEF])
    npc_effects, _ = apply_status_effect([], "POISONED", catalog=catalog, elapsed_ticks=0)
    mgr.state.entity_states["NPC_GUARD"] = {
        "hp": 40,
        "max_hp": 40,
        "status_effects": npc_effects,
    }
    mgr.state.in_game_time = 10

    import asyncio

    asyncio.run(run_due_time_events(mgr))

    npc_state = mgr.state.entity_states["NPC_GUARD"]
    assert npc_state["hp"] == 32  # -4 * 2 ticks
    assert npc_state["status_effects"][0]["ticks_fired"] == 2

    # Round-trip JSON copy simulates save/restore checkpoint payload fidelity
    restored = deepcopy(npc_state["status_effects"])
    assert restored[0]["next_tick_at"] == 15
    assert restored[0]["ticks_fired"] == 2


def test_ui_enrichment_clear_filters_and_gm_prompt_block() -> None:
    catalog = build_status_catalog([POISON_DEF, REGEN_DEF])
    effects: list = ["Blessed"]
    effects, _ = apply_status_effect(
        effects, "POISONED", catalog=catalog, stacks=2, elapsed_ticks=10
    )
    effects, _ = apply_status_effect(effects, "REGENERATING", catalog=catalog, elapsed_ticks=10)

    ui = enrich_status_effects_for_ui(effects, catalog, elapsed_ticks=12, time_system="calendar")
    assert len(ui) == 3
    poison_ui = next(item for item in ui if item["effect_id"] == "POISONED")
    assert poison_ui["stacks"] == 2
    assert poison_ui["remaining_ticks"] == 28
    assert poison_ui["next_tick_in"] == 3
    assert poison_ui["stat_modifiers"] == {"strength": -4}

    prompt_txt = status_effects_prompt_block(effects, catalog, elapsed_ticks=12)
    assert "Poisoned [poison] x2" in prompt_txt
    assert "Pale skin and trembling hands." in prompt_txt

    kept, cleared = clear_status_effects(effects, catalog=catalog, tag="antidote")
    assert len(cleared) == 1 and cleared[0][0]["effect_id"] == "POISONED"
    assert len(kept) == 2

    # Legacy RuleEngine.apply_event still works without duplicates even with dicts present
    avatar = SimpleNamespace(
        name="Hero",
        hp=50,
        stamina=50,
        mana=50,
        status_effects=list(effects),
        inventory=[],
    )
    from backend.engine.rules.rule_engine import GameEvent

    event = GameEvent(
        narrative_description="Hit",
        hp_change=0,
        stamina_change=0,
        mana_change=0,
        new_status_effects=["Blessed", "Poisoned"],
    )
    RuleEngine.apply_event(avatar, event, status_catalog=catalog, elapsed_ticks=12)
    assert len(avatar.status_effects) == 3
