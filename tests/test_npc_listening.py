"""The listen button follows who is here right now, not who was here at the last message."""

import pytest

from backend.engine.conversations.listening import can_listen
from backend.models.session_state import SessionState
from backend.models.world_entity import WorldEntity


def _npc(npc_id: str, scene: str, **fields) -> WorldEntity:
    return WorldEntity(
        id=npc_id,
        session_id="listen-1",
        entity_type="NPC",
        name=npc_id.title(),
        description="",
        current_scene_id=scene,
        **fields,
    )


def _state(scene: str, entity_states: dict | None = None) -> SessionState:
    return SessionState(
        session_id="listen-1", current_scene_id=scene, entity_states=entity_states or {}
    )


@pytest.mark.asyncio
async def test_listening_follows_the_live_scene(db_session):
    # Arrange
    db_session.add_all(
        [_npc("BRAM", "INN"), _npc("MARA", "INN"), _npc("TOM", "YARD"), _npc("REX", "YARD")]
    )
    rex = {"REX": {"current_scene_id": "INN"}}
    # Left over from older versions, which remembered the answer of the last message.
    stale = {"__conversations__": {"scene": "YARD", "listen_possible": False}}

    # Act / Assert
    assert await can_listen(db_session, _state("INN", stale))
    assert await can_listen(db_session, _state("YARD"))
    assert not await can_listen(db_session, _state("YARD", rex))
    assert not await can_listen(db_session, _state("CELLAR"))


@pytest.mark.asyncio
async def test_hidden_defeated_and_animals_do_not_count(db_session):
    # Arrange
    db_session.add_all(
        [_npc("BRAM", "INN"), _npc("MARA", "INN"), _npc("DOG", "INN", npc_type="ANIMAL")]
    )

    # Act / Assert
    assert await can_listen(db_session, _state("INN"))
    assert not await can_listen(db_session, _state("INN", {"MARA": {"is_hidden": True}}))
    assert not await can_listen(db_session, _state("INN", {"MARA": {"is_defeated": True}}))
