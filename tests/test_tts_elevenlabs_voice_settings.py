"""Tests for the server-wide ElevenLabs voice parameters (Admin -> Speech)."""

import json

import httpx
import pytest
from httpx import AsyncClient

from backend.api.routes.settings_normalization import normalize_tts_settings
from backend.engine.audio.elevenlabs_voice_settings import (
    normalize_voice_settings,
    request_voice_settings,
)
from tests.test_tts_api import _enable_tts_for_test_user
from tests.test_tts_stream import VOICE, _mock_elevenlabs

DEFAULTS = {
    "stability": 0.5,
    "similarity_boost": 0.75,
    "clone_strength": None,
    "style": 0.0,
    "speed": 1.0,
    "use_speaker_boost": True,
}
CUSTOM = {
    "stability": 0.8,
    "similarity_boost": 0.9,
    "clone_strength": 0.0,
    "style": 0.3,
    "speed": 1.1,
    "use_speaker_boost": False,
}


@pytest.mark.parametrize(
    "model", ["eleven_v3", "eleven_v4", "eleven_v4_turbo", "eleven_multilingual_v2"]
)
def test_defaults_send_the_same_request_as_before(model):
    # Act / Assert
    assert request_voice_settings(None, model) == {"stability": 0.5, "similarity_boost": 0.75}


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("eleven_v3", {"stability": 1.0, "similarity_boost": 0.9}),
        ("eleven_v4", {"stability": 0.8, "similarity_boost": 0.9, "clone_strength": 0.0}),
        ("eleven_v4_turbo", {"stability": 0.8, "similarity_boost": 0.9, "clone_strength": 0.0}),
        (
            "eleven_multilingual_v2",
            {key: value for key, value in CUSTOM.items() if key != "clone_strength"},
        ),
    ],
)
def test_each_model_gets_only_what_it_supports(model, expected):
    # Act / Assert
    assert request_voice_settings(CUSTOM, model) == expected


def test_invalid_stored_values_fall_back_one_by_one():
    # Act
    settings = normalize_voice_settings({"stability": 7, "speed": "fast", "style": 0.2, "x": 1})

    # Assert
    assert settings == {**DEFAULTS, "style": 0.2}


@pytest.mark.parametrize("raw", [None, {}, {"provider": "elevenlabs"}])
def test_existing_installations_get_the_defaults(raw):
    # Act / Assert
    assert normalize_tts_settings(raw)["elevenlabs_voice_settings"] == DEFAULTS


@pytest.mark.asyncio
async def test_admin_values_are_saved_and_out_of_range_is_refused(auth_client: AsyncClient):
    # Act
    saved = await auth_client.post(
        "/api/settings/tts", json={"provider": "elevenlabs", "elevenlabs_voice_settings": CUSTOM}
    )
    refused = await auth_client.post(
        "/api/settings/tts", json={"elevenlabs_voice_settings": {"speed": 3}}
    )
    stored = (await auth_client.get("/api/settings")).json()["tts_settings"]

    # Assert
    assert saved.status_code == 200
    assert refused.status_code == 422
    assert stored["elevenlabs_voice_settings"] == CUSTOM


@pytest.mark.asyncio
@pytest.mark.parametrize("slot", ["narration", "dialogue"])
@pytest.mark.parametrize("streaming", [True, False])
async def test_both_slots_and_playback_paths_send_the_values(
    auth_client: AsyncClient, monkeypatch, slot, streaming
):
    # Arrange
    await _enable_tts_for_test_user(
        provider="elevenlabs",
        elevenlabs_voice_id=VOICE,
        selected_model="eleven_v4",
        elevenlabs_voice_settings=CUSTOM,
        use_separate_dialogue=True,
        dialogue={"provider": "elevenlabs", "selected_model": "eleven_multilingual_v2"},
    )
    seen = _mock_elevenlabs(monkeypatch, lambda _r: httpx.Response(200, content=b"mp3"))
    model = "eleven_v4" if slot == "narration" else "eleven_multilingual_v2"
    payload = {"text": "Hello.", "slot": slot}

    # Act
    if streaming:
        token = (await auth_client.post("/api/tts/stream", json=payload)).json()["token"]
        await auth_client.get(f"/api/tts/stream/{token}")
    else:
        await auth_client.post("/api/tts/generate", json=payload)

    # Assert
    body = json.loads(seen[0].read())
    assert body["model_id"] == model
    assert body["voice_settings"] == request_voice_settings(CUSTOM, model)


@pytest.mark.asyncio
@pytest.mark.parametrize("url", ["/api/settings/test-tts", "/api/tts/test-connection"])
async def test_speech_tests_use_the_values(auth_client: AsyncClient, monkeypatch, url):
    # Arrange
    await _enable_tts_for_test_user(
        provider="elevenlabs",
        elevenlabs_voice_id=VOICE,
        selected_model="eleven_v4",
        elevenlabs_voice_settings=CUSTOM,
    )
    seen = _mock_elevenlabs(monkeypatch, lambda _r: httpx.Response(200, content=b"mp3"))

    # Act
    await auth_client.post(url)

    # Assert
    assert json.loads(seen[0].read())["voice_settings"]["stability"] == 0.8
