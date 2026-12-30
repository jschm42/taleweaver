"""Tests for the ElevenLabs voice list and deterministic NPC voice casting."""

import json

from sqlalchemy import select

from backend.engine.audio import elevenlabs_voices
from backend.engine.audio.elevenlabs_voices import (
    load_voice_catalog,
    resolve_voice_reference,
    storable_voice_or_none,
)
from backend.engine.audio.voice_casting import (
    CastingCandidate,
    VoiceSetup,
    cast_npc_voices,
    cast_voices,
    infer_voice_gender,
)


def _voice(voice_id: str, name: str, gender):
    return {
        "id": voice_id,
        "name": name,
        "gender": gender,
        "age": "",
        "accent": "",
        "description": "",
        "good_for": [],
    }


NARRATOR = "N" * 20
VOICES = [
    _voice(NARRATOR, "Narrator", "male"),
    _voice("F" * 20, "Fiona", "female"),
    _voice("G" * 20, "Grace", "female"),
    _voice("M" * 20, "Marcus", "male"),
    _voice("O" * 20, "Otto", "male"),
]
_GENDER_BY_ID = {v["id"]: v["gender"] for v in VOICES}


def test_infer_gender_from_description_wording():
    # Arrange / Act / Assert
    assert infer_voice_gender("A broad woman with a ledger tucked under her arm.") == "female"
    assert infer_voice_gender("He leans on his counter and adjusts his glasses.") == "male"
    assert infer_voice_gender("A robot made of rusted scrap.") is None


def test_cast_voices_matches_gender_and_avoids_narrator():
    # Arrange
    candidates = [
        CastingCandidate("BOSS", "A broad woman; she counts caps."),
        CastingCandidate("CLERK", "He wears glasses and fusses over his papers."),
    ]

    # Act
    cast = cast_voices(candidates, VOICES, reserved=[NARRATOR])

    # Assert
    assert _GENDER_BY_ID[cast["BOSS"]] == "female"
    assert _GENDER_BY_ID[cast["CLERK"]] == "male"
    assert NARRATOR not in cast.values()


def test_cast_voices_keeps_listed_voice_and_avoids_duplicates():
    # Arrange
    candidates = [
        CastingCandidate("GUARD", "He grunts.", "M" * 20),
        CastingCandidate("SMITH", "He hammers."),
    ]

    # Act
    cast = cast_voices(candidates, VOICES, reserved=[NARRATOR])

    # Assert
    assert cast["GUARD"] == "M" * 20
    assert cast["SMITH"] == "O" * 20


def test_removed_voice_falls_back_to_narrator_voice():
    # Arrange
    candidates = [CastingCandidate("WITCH", "She cackles.", "X" * 20)]

    # Act
    cast = cast_voices(candidates, VOICES)

    # Assert
    assert cast["WITCH"] is None


def test_cast_voices_is_deterministic():
    # Arrange
    candidates = [CastingCandidate("WITCH", "She cackles.")]

    # Act / Assert
    assert cast_voices(candidates, VOICES) == cast_voices(candidates, VOICES)


def test_gemini_casts_list_voices_too():
    """Voices are cast for every provider; Google speaks the ones the admin mapped."""
    # Arrange
    setup = VoiceSetup("google", "Puck", VOICES)

    # Act
    cast = cast_npc_voices(setup, [CastingCandidate("GUARD", "He grunts.", "M" * 20)])

    # Assert
    assert cast == {"GUARD": "M" * 20}


def test_resolve_voice_reference_accepts_id_or_name():
    # Arrange / Act / Assert
    assert resolve_voice_reference("fiona", VOICES) == "F" * 20
    assert resolve_voice_reference("G" * 20, VOICES) == "G" * 20
    assert resolve_voice_reference("Nobody", VOICES) is None


def test_bundled_voice_list_is_valid():
    # Arrange
    raw = json.loads(elevenlabs_voices.BUNDLED_VOICE_LIST.read_text(encoding="utf-8"))

    # Act
    voices = load_voice_catalog()

    # Assert
    assert voices
    assert len(voices) == len(raw["voices"])
    assert len({v["id"] for v in voices}) == len(voices)


def test_data_dir_voice_list_overrides_bundled_list(tmp_path, monkeypatch):
    # Arrange
    from backend.core.config import settings

    override = tmp_path / "voices" / "elevenlabs_voices.json"
    override.parent.mkdir()
    override.write_text(
        json.dumps({"voices": [{"id": "A" * 20, "name": "Only"}, {"id": "bad", "name": "X"}]}),
        encoding="utf-8",
    )
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))

    # Act
    voices = load_voice_catalog()

    # Assert
    assert [v["name"] for v in voices] == ["Only"]


def test_custom_voice_is_always_used_and_not_given_to_others():
    # Arrange
    custom = "C" * 20
    candidates = [
        CastingCandidate("HERO", "He waits.", f"custom:{custom}"),
        CastingCandidate("SMITH", "He hammers."),
    ]

    # Act
    cast = cast_voices(candidates, VOICES)

    # Assert
    assert cast["HERO"] == custom
    assert cast["SMITH"] != custom


def test_storable_voice_accepts_list_and_custom_ids_only():
    # Arrange / Act / Assert
    assert storable_voice_or_none("M" * 20) == "M" * 20
    assert storable_voice_or_none(f"custom:{'C' * 20}") == f"custom:{'C' * 20}"
    assert storable_voice_or_none("custom:short") is None
    assert storable_voice_or_none("Waitress Betty") is None
    assert storable_voice_or_none("") is None


async def test_voice_metadata_includes_protagonist(auth_client):
    # Arrange
    from backend.engine.audio.voice_casting import PROTAGONIST_VOICE_KEY
    from backend.engine.sessions.adventure_logic import AdventureLogic
    from tests.conftest import TestSessionLocal
    from tests.test_adventures_api import _create_adventure

    ids = await _create_adventure(auth_client, "Voice Quest")

    # Act
    async with TestSessionLocal() as db:
        metadata = await AdventureLogic.get_npc_metadata(db, None, ids["game_id"])

    # Assert
    protagonist = metadata[PROTAGONIST_VOICE_KEY]
    assert protagonist["entity_type"] == "PROTAGONIST"
    assert protagonist["name"]


def test_new_npcs_do_not_change_the_voices_already_heard():
    # Arrange
    voices = load_voice_catalog()
    cast_so_far = [CastingCandidate(f"NPC_{n}", "He waits.") for n in range(6)]
    before = cast_voices(cast_so_far, voices)

    # Act
    joined = [CastingCandidate(f"SPAWNED_{n}", "He appears.") for n in range(6)]
    after = cast_voices(cast_so_far + joined, voices)

    # Assert
    assert {npc_id: after[npc_id] for npc_id in before} == before
    assert len(set(after.values())) == len(after)


def test_voice_list_changes_only_move_npcs_that_lost_their_voice():
    # Arrange
    voices = load_voice_catalog()
    candidates = [CastingCandidate("GUARD", "He grunts.")]
    chosen = cast_voices(candidates, voices)["GUARD"]
    unused = next(v["id"] for v in voices if v["gender"] == "male" and v["id"] != chosen)

    # Act
    shorter = cast_voices(candidates, [v for v in voices if v["id"] != unused])
    without_own = cast_voices(candidates, [v for v in voices if v["id"] != chosen])

    # Assert
    assert shorter["GUARD"] == chosen
    assert without_own["GUARD"] not in (None, chosen)


async def test_npcs_spawned_in_a_session_leave_the_other_voices_alone(auth_client):
    # Arrange
    from backend.engine.sessions.adventure_logic import AdventureLogic
    from backend.models.world_entity import WorldEntity
    from tests.conftest import TestSessionLocal
    from tests.test_adventures_api import _create_adventure

    ids = await _create_adventure(auth_client, "Voice Quest")

    def _npc(npc_id: str) -> WorldEntity:
        return WorldEntity(
            id=npc_id,
            session_id=ids["game_id"],
            entity_type="NPC",
            current_scene_id="START",
            name=npc_id.title(),
            description="He waits.",
        )

    async with TestSessionLocal() as db:
        db.add_all([_npc(f"M_{n}") for n in range(4)])
        await db.commit()
        before = await AdventureLogic.get_npc_metadata(db, None, ids["game_id"])

        # Act: ids that sort before the existing ones, as the session index returns them first
        db.add_all([_npc(f"A_{n}") for n in range(8)])
        await db.commit()
        after = await AdventureLogic.get_npc_metadata(db, None, ids["game_id"])

    # Assert
    assert {key: after[key]["voice"] for key in before} == {
        key: value["voice"] for key, value in before.items()
    }


async def test_session_keeps_its_cast_voices(auth_client):
    # Arrange
    from backend.engine.audio.voice_casting import PROTAGONIST_VOICE_KEY
    from backend.engine.sessions.adventure_logic import AdventureLogic
    from backend.engine.sessions.session_snapshot import _dump_row, _restore_rows
    from backend.models.session_state import SessionState
    from backend.models.world_entity import WorldEntity
    from tests.conftest import TestSessionLocal
    from tests.server_settings_helpers import seed_server_settings
    from tests.test_adventures_api import _create_adventure

    ids = await _create_adventure(auth_client, "Voice Quest")
    session_id = ids["game_id"]

    def _npc(npc_id: str, voice: str | None = None) -> WorldEntity:
        return WorldEntity(
            id=npc_id,
            session_id=session_id,
            entity_type="NPC",
            current_scene_id="START",
            name=npc_id.title(),
            description="He waits.",
            voice=voice,
        )

    async def _npc_row(db) -> WorldEntity:
        return (
            await db.execute(
                select(WorldEntity).where(
                    WorldEntity.session_id == session_id, WorldEntity.id == "GUARD"
                )
            )
        ).scalar_one()

    async with TestSessionLocal() as db:
        db.add(_npc("GUARD"))
        await db.commit()
        # Speech is off: nothing is stored yet.
        await AdventureLogic.get_npc_metadata(db, None, session_id)
        assert (await _npc_row(db)).voice is None
        early_save = _dump_row(await _npc_row(db))
        await db.commit()

    async with TestSessionLocal() as db:
        await seed_server_settings(db, tts_settings={"enabled": True, "provider": "elevenlabs"})
        await db.commit()

    # Act: loading the game stores the voices; later another NPC claims the guard's voice.
    first = (await auth_client.get(f"/api/adventures/{session_id}/chat")).json()["npc_metadata"]
    async with TestSessionLocal() as db:
        assert (await _npc_row(db)).voice == first["GUARD"]["voice"]
        rival = _npc("RIVAL", voice=first["GUARD"]["voice"])
        db.add(rival)
        state = (
            await db.execute(select(SessionState).where(SessionState.session_id == session_id))
        ).scalar_one()
        await db.flush()
        await _restore_rows(db, WorldEntity, state, [early_save, _dump_row(rival)])
        await db.commit()
    second = (await auth_client.get(f"/api/adventures/{session_id}/chat")).json()["npc_metadata"]

    # Assert
    for key in ("GUARD", PROTAGONIST_VOICE_KEY):
        assert first[key]["voice"]
        assert second[key]["voice"] == first[key]["voice"]
