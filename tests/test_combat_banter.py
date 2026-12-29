"""Tests for NPC battle banter at the end of every few combat rounds."""

import pytest

from backend.engine.turn.combat.banter import (
    FALLBACK_LINES,
    MAX_BANTER_CHARS,
    CombatBanterMixin,
    battle_mood,
    clean_banter_line,
    highest_initiative_enemy,
)
from backend.engine.turn.turn_manager import GameTurnManager
from tests.test_combat_encounters import SESSION_ID, _patch_dice, _play, _seed


def test_battle_mood_compares_hp_ratios():
    # Arrange
    healthy = {"hp": 90, "max_hp": 100}
    wounded = {"hp": 20, "max_hp": 100}

    # Act / Assert
    assert battle_mood(healthy, wounded) == "winning"
    assert battle_mood(wounded, healthy) == "losing"
    assert battle_mood(healthy, healthy) == "even"


def test_clean_banter_line_strips_quotes_and_caps_length():
    # Arrange
    quoted = '  "You call that a swing?"  '
    long_line = "word " * 80

    # Act
    cleaned = clean_banter_line(quoted)
    capped = clean_banter_line(long_line)

    # Assert
    assert cleaned == "You call that a swing?"
    assert len(capped) == MAX_BANTER_CHARS
    assert capped.endswith("…")


def test_banter_is_scheduled_every_three_to_four_rounds(monkeypatch):
    # Arrange
    monkeypatch.setattr("backend.engine.turn.turn_manager.random.randint", lambda *_a: 3)
    mixin = CombatBanterMixin()
    combat = {"round": 2}

    # Act
    due_round_two = mixin._banter_due(combat)
    combat["round"] = 3
    due_round_three = mixin._banter_due(combat)
    CombatBanterMixin._schedule_next_banter(combat, 3)

    # Assert
    assert due_round_two is False
    assert due_round_three is True
    assert combat["next_banter_round"] == 6


@pytest.mark.asyncio
async def test_round_end_adds_llm_banter_for_engaged_enemy(setup_test_db, monkeypatch):
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        # Arrange
        user, _avatar, _state = await _seed(db)
        _patch_dice(monkeypatch)
        monkeypatch.setattr(CombatBanterMixin, "_banter_due", lambda _self, _combat: True)

        async def fake_line(_self, _combat, _speaker, _mood):
            return "You fight like a startled chicken."

        monkeypatch.setattr(CombatBanterMixin, "_llm_banter_line", fake_line)
        manager = GameTurnManager(db, SESSION_ID, user)
        await _play(manager, "/fight GOBLIN")

        # Act
        await _play(manager, "/attack GOBLIN")

        # Assert
        combat = manager._read_combat_state()
        banter = [e for e in combat["log"] if e["type"] == "banter"]
        assert len(banter) == 2
        assert banter[-1]["data"] == {
            "kind": "banter",
            "actor": "GOBLIN",
            "line": "You fight like a startled chicken.",
        }
        assert banter[-1]["text"] == 'Goblin: "You fight like a startled chicken."'


@pytest.mark.asyncio
async def test_banter_falls_back_to_canned_line_without_llm(setup_test_db, monkeypatch):
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        # Arrange
        user, _avatar, _state = await _seed(db)
        _patch_dice(monkeypatch)
        monkeypatch.setattr(CombatBanterMixin, "_banter_due", lambda _self, _combat: True)
        monkeypatch.setattr(CombatBanterMixin, "_small_llm", lambda _self: None)
        manager = GameTurnManager(db, SESSION_ID, user)
        await _play(manager, "/fight GOBLIN")

        # Act
        await _play(manager, "/attack GOBLIN")

        # Assert
        combat = manager._read_combat_state()
        banter = next(e for e in combat["log"] if e["type"] == "banter")
        all_fallbacks = {line for lines in FALLBACK_LINES.values() for line in lines}
        assert banter["data"]["line"] in all_fallbacks


def test_highest_initiative_enemy_ignores_player_allies_and_bystanders():
    combat = {
        "enemies": [
            {"id": "GOBLIN", "name": "Goblin", "engaged": True, "hp": 25},
            {"id": "ORC", "name": "Orc", "engaged": True, "hp": 40},
            {"id": "WATCHER", "name": "Watcher", "engaged": False, "hp": 30},
        ],
        "initiative": [
            {"id": "PLAYER", "name": "Hero", "total": 22},
            {"id": "COMPANION", "name": "Gizmo", "total": 20},
            {"id": "WATCHER", "name": "Watcher", "total": 19},
            {"id": "ORC", "name": "Orc", "total": 16},
            {"id": "GOBLIN", "name": "Goblin", "total": 10},
        ],
    }

    speaker = highest_initiative_enemy(combat)
    assert speaker is not None
    assert speaker["id"] == "ORC"


@pytest.mark.asyncio
async def test_fight_start_adds_opening_banter_from_highest_initiative_enemy(
    setup_test_db, monkeypatch
):
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        # Arrange
        user, _avatar, _state = await _seed(db)
        _patch_dice(monkeypatch)
        seen_moods: list[str] = []

        async def fake_line(_self, _combat, speaker, mood):
            seen_moods.append(mood)
            return f"No trespasser survives {speaker['name']}'s watch!"

        monkeypatch.setattr(CombatBanterMixin, "_llm_banter_line", fake_line)
        manager = GameTurnManager(db, SESSION_ID, user)

        # Act
        await _play(manager, "/fight GOBLIN")

        # Assert
        combat = manager._read_combat_state()
        opening_banter = [e for e in combat["log"] if e["type"] == "banter"]
        assert seen_moods == ["opening"]
        assert len(opening_banter) == 1
        assert opening_banter[0]["data"] == {
            "kind": "banter",
            "actor": "GOBLIN",
            "line": "No trespasser survives Goblin's watch!",
        }
        assert opening_banter[0]["text"] == 'Goblin: "No trespasser survives Goblin\'s watch!"'


@pytest.mark.asyncio
async def test_animal_npc_skips_spoken_opening_banter(monkeypatch, setup_test_db):
    from sqlalchemy import select

    from backend.models.world_entity import WorldEntity
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        # Arrange
        user, _avatar, _state = await _seed(db)
        goblin = await db.execute(select(WorldEntity).where(WorldEntity.id == "GOBLIN"))
        goblin_row = goblin.scalars().first()
        goblin_row.npc_type = "ANIMAL"
        await db.commit()
        _patch_dice(monkeypatch)
        manager = GameTurnManager(db, SESSION_ID, user)

        # Act
        await _play(manager, "/fight GOBLIN")

        # Assert
        combat = manager._read_combat_state()
        assert [e for e in combat["log"] if e["type"] == "banter"] == []
