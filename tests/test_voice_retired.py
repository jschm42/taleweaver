"""Retired ElevenLabs voices: stored ids and names are spoken by their successor."""

import json
import zipfile
from pathlib import Path

import pytest

from backend.api.routes.settings_normalization import normalize_tts_settings
from backend.engine.audio.elevenlabs_voices import (
    custom_voice_id,
    load_voice_catalog,
    resolve_voice_reference,
)
from backend.engine.audio.retired_voices import RETIRED_VOICES, SUCCESSOR_IDS
from backend.engine.audio.speaker_voice import NarratorVoices, resolve_speaker_voices
from backend.engine.audio.tts_slots import DIALOGUE_SLOT, slot_profile
from backend.engine.audio.voice_casting import CastingCandidate, cast_voices
from backend.engine.audio.voice_map_transfer import merge_import
from backend.engine.audio.voice_provider_map import (
    build_voice_map,
    effective_voice_map,
    mapping_rows,
)

SARAH = "EXAVITQu4vr4xnSDxMaL"
TALIA = "OZ0L6eISlOejga3XjDFt"
DEFAULT_ADVENTURES = Path(__file__).resolve().parents[1] / "adventures" / "default"


def test_voice_list_holds_every_successor_and_no_retired_voice():
    # Arrange
    listed = {voice["id"] for voice in load_voice_catalog()}
    replaced = {voice.successor_id for voice in RETIRED_VOICES if voice.name != "Harry"}

    # Act / Assert
    assert not listed & SUCCESSOR_IDS.keys()
    assert replaced <= listed
    assert not SUCCESSOR_IDS.keys() & set(SUCCESSOR_IDS.values())


def test_stored_retired_voices_are_cast_as_their_successor():
    # Arrange
    candidates = [
        CastingCandidate("MNEMOS", "", SARAH),
        CastingCandidate("OWN", "", f"custom:{SARAH}"),
    ]

    # Act
    cast = cast_voices(candidates, load_voice_catalog())

    # Assert
    assert cast == {"MNEMOS": TALIA, "OWN": TALIA}
    assert custom_voice_id(f"custom:{SARAH}") == TALIA


@pytest.mark.parametrize("reference", [SARAH, "Sarah", "Talia", TALIA])
def test_manifest_references_resolve_to_the_successor(reference):
    assert resolve_voice_reference(reference, load_voice_catalog()) == TALIA


def test_retired_name_needs_its_successor_in_the_list():
    voices = [{"id": "F" * 20, "name": "Fiona"}]

    assert resolve_voice_reference("Sarah", voices) is None


def test_saved_mapping_follows_the_successor():
    # Arrange / Act / Assert
    assert effective_voice_map({SARAH: {"google": "Kore"}}) == {TALIA: {"google": "Kore"}}
    for saved in (
        {SARAH: {"google": "Kore"}, TALIA: {"google": "Leda"}},
        {TALIA: {"google": "Leda"}, SARAH: {"google": "Kore"}},
    ):
        assert effective_voice_map(saved) == {TALIA: {"google": "Leda"}}


@pytest.mark.parametrize(
    ("provider", "expected"),
    [("google", "Kore"), ("elevenlabs", "Puck"), ("custom_openai", "Puck")],
)
def test_lines_with_a_retired_id_keep_a_voice(provider, expected):
    # Arrange
    narrator = NarratorVoices("Puck", SARAH)

    # Act
    spoken = resolve_speaker_voices(provider, narrator, {TALIA: {"google": "Kore"}}, SARAH)
    narration = resolve_speaker_voices("elevenlabs", narrator, {}, None)

    # Assert
    assert spoken.voice == expected
    assert spoken.elevenlabs_voice_id == TALIA
    assert narration.elevenlabs_voice_id == TALIA


def test_configured_narrator_voices_use_the_successor():
    # Arrange
    settings = {
        "provider": "elevenlabs",
        "elevenlabs_voice_id": SARAH,
        "use_separate_dialogue": True,
        "dialogue": {"provider": "elevenlabs", "elevenlabs_voice_id": "nPczCjzI2devNBz1zQrb"},
    }

    # Act / Assert
    assert slot_profile(settings)["elevenlabs_voice_id"] == TALIA
    assert slot_profile(settings, DIALOGUE_SLOT)["elevenlabs_voice_id"] == "8dEUmyPMdDdK91vboYih"
    assert normalize_tts_settings(settings)["elevenlabs_voice_id"] == TALIA


@pytest.mark.parametrize("row", [{"elevenlabs_id": SARAH}, {"name": "Sarah"}])
def test_older_mapping_files_can_still_be_imported(row):
    # Arrange
    table = mapping_rows(load_voice_catalog(), {})

    # Act
    result = merge_import(table, [{**row, "google_voice": "Kore"}])

    # Assert
    assert (result.matched, result.unknown) == (1, [])
    assert next(r for r in result.rows if r["id"] == TALIA)["google"] == "Kore"
    assert build_voice_map([{"id": SARAH, "google": "Kore"}], {TALIA}) == (
        {TALIA: {"google": "Kore"}},
        [],
    )


def test_own_voice_list_with_retired_ids_is_translated(tmp_path, monkeypatch):
    # Arrange
    from backend.core.config import settings

    override = tmp_path / "voices" / "elevenlabs_voices.json"
    override.parent.mkdir()
    entries = [{"id": SARAH, "name": "Sarah"}, {"id": TALIA, "name": "Talia"}]
    override.write_text(json.dumps({"voices": entries}), encoding="utf-8")
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))

    # Act
    voices = load_voice_catalog()

    # Assert
    assert [(v["id"], v["name"]) for v in voices] == [(TALIA, "Sarah")]


@pytest.mark.parametrize("path", sorted(DEFAULT_ADVENTURES.glob("*.adz")), ids=lambda p: p.stem)
def test_bundled_adventures_use_no_retired_voice(path):
    with zipfile.ZipFile(path) as archive:
        manifest = archive.read("adventure.adv").decode("utf-8")

    assert not [voice_id for voice_id in SUCCESSOR_IDS if voice_id in manifest]
