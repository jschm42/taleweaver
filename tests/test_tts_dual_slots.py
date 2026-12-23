"""Two speech slots: the Game Master (narration) setup and a separate dialogue setup.

Covers the admin settings normalization, the in-game per-session override and the request
routing of ``/tts/generate`` and ``/tts/stream`` by slot.
"""

from unittest.mock import patch

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.session_state_settings import apply_state_settings
from backend.api.routes.settings_normalization import normalize_tts_settings
from backend.core.security import encryption_util
from backend.engine.audio.tts_slots import (
    DIALOGUE_SLOT,
    NARRATION_SLOT,
    clean_slot_overrides,
    merge_slot_override,
    prompt_vocal_direction,
    slot_profile,
    slot_summaries,
)
from backend.models.session_state import SessionState
from backend.schemas.session import GameSessionUpdate
from tests.conftest import TestSessionLocal
from tests.server_settings_helpers import seed_server_settings
from tests.test_tts_api import _create_template_avatar_and_session

DIALOGUE_VOICE = "D" * 20
NARRATION_VOICE = "N" * 20


def _separate_settings(**overrides: object) -> dict:
    """Admin settings: Gemini for the Game Master, ElevenLabs for spoken character lines."""
    return {
        "enabled": True,
        "provider": "google",
        "selected_model": "gemini-3.8-flash-tts",
        "selected_voice": "Puck",
        "use_vocal_tags": True,
        "use_separate_dialogue": True,
        "dialogue": {
            "provider": "elevenlabs",
            "selected_model": "eleven_v4",
            "elevenlabs_voice_id": DIALOGUE_VOICE,
        },
        **overrides,
    }


async def _seed_tts_settings(settings: dict) -> None:
    """Stores the TTS settings server-wide with keys for both providers."""
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db,
            tts_settings=settings,
            encrypted_api_keys={
                "google": encryption_util.encrypt_key("google-key"),
                "elevenlabs": encryption_util.encrypt_key("eleven-key"),
            },
        )
        await db.commit()


async def _store_session_slot_override(session_id: str, overrides: dict) -> None:
    """Stores the player's in-game speech setup on the session's state."""
    async with TestSessionLocal() as db:
        state = (
            (
                await db.execute(
                    select(SessionState).where(SessionState.session_id == session_id).limit(1)
                )
            )
            .scalars()
            .first()
        )
        if state is None:
            state = SessionState(session_id=session_id, current_scene_id="START", entity_states={})
            db.add(state)
        state.entity_states = {**(state.entity_states or {}), "__tts_slots__": overrides}
        await db.commit()


def test_dialogue_setup_inherits_narration_while_not_separate():
    # Arrange / Act
    normalized = normalize_tts_settings(
        {"provider": "elevenlabs", "selected_model": "eleven_v4", "elevenlabs_voice_id": "x" * 20}
    )

    # Assert
    assert normalized["use_separate_dialogue"] is False
    assert normalized["dialogue"]["provider"] == "elevenlabs"
    assert normalized["dialogue"]["elevenlabs_voice_id"] == "x" * 20
    assert "custom_openai_url" not in normalized["dialogue"]


def test_separate_dialogue_setup_is_kept_and_normalized():
    # Arrange / Act
    normalized = normalize_tts_settings(_separate_settings())

    # Assert
    assert normalized["use_separate_dialogue"] is True
    assert normalized["provider"] == "google"
    assert normalized["dialogue"]["provider"] == "elevenlabs"
    assert normalized["dialogue"]["selected_model"] == "eleven_v4"
    assert normalized["dialogue"]["elevenlabs_voice_id"] == DIALOGUE_VOICE
    assert normalized["dialogue"]["use_vocal_tags"] is True


def test_slot_profile_uses_dialogue_only_while_separate():
    # Arrange
    settings = normalize_tts_settings(_separate_settings())

    # Act / Assert
    assert slot_profile(settings, NARRATION_SLOT)["provider"] == "google"
    assert slot_profile(settings, DIALOGUE_SLOT)["provider"] == "elevenlabs"
    settings["use_separate_dialogue"] = False
    assert slot_profile(settings, DIALOGUE_SLOT)["provider"] == "google"


def test_session_override_only_replaces_allowed_speech_fields():
    # Arrange
    raw = {
        "dialogue": {
            "provider": "google",
            "selected_voice": "Kore",
            "custom_openai_url": "http://localhost:9999/v1",
            "enabled": False,
        },
        "unknown_slot": {"provider": "google"},
    }

    # Act
    cleaned = clean_slot_overrides(raw)

    # Assert
    assert cleaned == {"dialogue": {"provider": "google", "selected_voice": "Kore"}}


def test_merge_slot_override_keeps_admin_fields_it_does_not_set():
    # Arrange
    profile = {
        "provider": "elevenlabs",
        "selected_model": "eleven_v4",
        "custom_openai_url": "http://x/v1",
    }

    # Act
    merged = merge_slot_override(profile, {"provider": "google", "selected_voice": "Kore"})

    # Assert
    assert merged["provider"] == "google"
    assert merged["selected_model"] == "eleven_v4"
    assert merged["custom_openai_url"] == "http://x/v1"


def test_prompt_asks_for_vocal_tags_when_only_dialogue_supports_them():
    # Arrange: browser narration cannot use tags, ElevenLabs dialogue can.
    settings = {
        "provider": "browser",
        "use_separate_dialogue": True,
        "dialogue": {
            "provider": "elevenlabs",
            "selected_model": "eleven_v4",
            "use_vocal_tags": True,
        },
    }

    # Act
    provider, use_tags = prompt_vocal_direction(settings)

    # Assert
    assert (provider, use_tags) == ("elevenlabs", True)


def test_slot_summaries_report_provider_capabilities():
    # Arrange
    settings = normalize_tts_settings(
        _separate_settings(dialogue={"provider": "browser", "browser_voice": "Hedda"})
    )

    # Act
    summaries = slot_summaries(settings)

    # Assert
    assert summaries["narration"] == {
        "provider": "google",
        "browser": False,
        "streaming": False,
        "vocal_tags": True,
    }
    assert summaries["dialogue"]["browser"] is True
    assert summaries["dialogue"]["streaming"] is False


def test_session_settings_store_cleaned_slot_setup():
    # Arrange
    state = SessionState(session_id="s-1", entity_states={"door_1": {"open": True}})
    payload = GameSessionUpdate(
        tts_slots={"narration": {"provider": "google", "selected_voice": "Kore"}}
    )

    # Act
    with patch("backend.api.routes.adventures.session_state_settings.flag_modified"):
        apply_state_settings(state, payload)

    # Assert
    assert state.entity_states["door_1"] == {"open": True}
    assert state.entity_states["__tts_slots__"] == {
        "narration": {"provider": "google", "selected_voice": "Kore"}
    }


def _capture_generate_calls(monkeypatch) -> list[dict]:
    """Patches the speech engine so the request route is observable without provider calls."""
    captured: list[dict] = []

    async def fake_generate_speech(**kwargs):
        captured.append(kwargs)
        return "/data/audio/test.wav"

    monkeypatch.setattr(
        "backend.api.routes.tts_api.TTSEngine.generate_speech", fake_generate_speech
    )
    return captured


@pytest.mark.asyncio
async def test_generate_routes_dialogue_slot_to_dialogue_setup(auth_client, monkeypatch):
    # Arrange
    await _seed_tts_settings(_separate_settings())
    captured = _capture_generate_calls(monkeypatch)

    # Act
    narration = await auth_client.post("/api/tts/generate", json={"text": "The door creaks."})
    dialogue = await auth_client.post(
        "/api/tts/generate", json={"text": "Halt!", "slot": "dialogue"}
    )

    # Assert
    assert (narration.status_code, dialogue.status_code) == (200, 200)
    assert captured[0]["provider"] == "google"
    assert captured[0]["voice"] == "Puck"
    assert captured[1]["provider"] == "elevenlabs"
    assert captured[1]["elevenlabs_voice_id"] == DIALOGUE_VOICE


@pytest.mark.asyncio
async def test_session_slot_override_wins_over_admin_setup(auth_client, monkeypatch):
    # Arrange
    await _seed_tts_settings(_separate_settings())
    await _create_template_avatar_and_session(
        template_id="slot-tpl", avatar_id="slot-avatar", session_id="slot-session-1"
    )
    await _store_session_slot_override(
        "slot-session-1", {"dialogue": {"provider": "google", "selected_voice": "Kore"}}
    )
    captured = _capture_generate_calls(monkeypatch)

    # Act
    resp = await auth_client.post(
        "/api/tts/generate",
        json={"text": "Halt!", "slot": "dialogue", "session_id": "slot-session-1"},
    )

    # Assert
    assert resp.status_code == 200
    assert captured[0]["provider"] == "google"
    assert captured[0]["voice"] == "Kore"


@pytest.mark.asyncio
async def test_stream_uses_the_slot_provider(auth_client):
    # Arrange: ElevenLabs reads narration, Gemini the dialogue lines.
    await _seed_tts_settings(
        {
            "enabled": True,
            "provider": "elevenlabs",
            "selected_model": "eleven_v4",
            "elevenlabs_voice_id": NARRATION_VOICE,
            "use_vocal_tags": True,
            "use_separate_dialogue": True,
            "dialogue": {"provider": "google", "selected_voice": "Kore"},
        }
    )

    # Act
    narration = await auth_client.post("/api/tts/stream", json={"text": "The hall is quiet."})
    dialogue = await auth_client.post("/api/tts/stream", json={"text": "Halt!", "slot": "dialogue"})

    # Assert
    assert narration.status_code == 200
    assert dialogue.status_code == 409


@pytest.mark.asyncio
async def test_admin_saves_dialogue_setup_and_settings_report_the_slots(auth_client):
    # Arrange
    payload = {
        "enabled": True,
        "provider": "google",
        "selected_model": "gemini-3.8-flash-tts",
        "selected_voice": "Puck",
        "use_vocal_tags": True,
        "use_streaming": False,
        "auto_speak": True,
        "speech_rate": 1.0,
        "use_separate_dialogue": True,
        "dialogue": {
            "provider": "elevenlabs",
            "selected_model": "eleven_v4",
            "elevenlabs_voice_id": DIALOGUE_VOICE,
        },
    }

    # Act
    saved = await auth_client.post("/api/settings/tts", json=payload)
    resp = await auth_client.get("/api/settings?include_available_constants=false")

    # Assert
    assert saved.status_code == 200
    data = resp.json()
    assert data["tts_settings"]["use_separate_dialogue"] is True
    assert data["tts_settings"]["dialogue"]["provider"] == "elevenlabs"
    assert data["tts_settings"]["dialogue"]["elevenlabs_voice_id"] == DIALOGUE_VOICE
    assert data["tts_slots"]["narration"]["provider"] == "google"
    assert data["tts_slots"]["dialogue"]["provider"] == "elevenlabs"
    assert data["tts_slots"]["dialogue"]["streaming"] is True
    assert "browser" in data["available_tts_providers"]
