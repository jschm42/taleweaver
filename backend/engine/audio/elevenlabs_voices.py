"""The curated ElevenLabs voice list used for per-character voices.

The list lives in ``backend/core/elevenlabs_voices.json`` and can be overridden without code changes
by ``DATA_DIR/voices/elevenlabs_voices.json``. The editor voice picker, automatic casting and the
world builder only offer voices from this list. It is reloaded when the file changes.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Final, Optional, TypedDict

from backend.core.config import settings
from backend.engine.audio.retired_voices import current_voice_id, successor_by_name

logger = logging.getLogger(__name__)

BUNDLED_VOICE_LIST: Final = Path(__file__).resolve().parents[2] / "core" / "elevenlabs_voices.json"
# ElevenLabs voice ids are 20 alphanumeric characters (e.g. 21m00Tcm4TlvDq8ikWAM).
_VOICE_ID_PATTERN: Final = re.compile(r"^[A-Za-z0-9]{20}$")


class VoiceOption(TypedDict, total=False):
    id: str
    name: str
    gender: Optional[str]
    age: str
    accent: str
    description: str
    good_for: list[str]
    best_for: list[str]
    # Suggested voices for the other providers (used until an admin saves the voice mapping).
    google_voice: str
    openai_compatible_voice: str


_cache: dict[str, Any] = {"key": None, "voices": []}


def looks_like_voice_id(value: object) -> bool:
    return isinstance(value, str) and bool(_VOICE_ID_PATTERN.match(value))


# A voice id chosen by hand (any voice of the account) is stored as "custom:<id>", so it is not
# mistaken for a list voice that was removed (those fall back to the narrator voice).
CUSTOM_VOICE_PREFIX: Final = "custom:"


def custom_voice_id(value: object) -> Optional[str]:
    """The voice id of a stored custom voice ("custom:<id>"), else ``None``.

    A retired ElevenLabs voice is returned as its successor.
    """
    if not isinstance(value, str) or not value.startswith(CUSTOM_VOICE_PREFIX):
        return None
    voice_id = value[len(CUSTOM_VOICE_PREFIX) :]
    return current_voice_id(voice_id) if looks_like_voice_id(voice_id) else None


def is_storable_voice(value: object) -> bool:
    """A list voice id or a custom voice ("custom:<id>")."""
    return looks_like_voice_id(value) or custom_voice_id(value) is not None


def voice_list_path() -> Path:
    override = Path(settings.DATA_DIR) / "voices" / "elevenlabs_voices.json"
    return override if override.is_file() else BUNDLED_VOICE_LIST


def _text(raw: dict[str, Any], key: str) -> str:
    return str(raw.get(key) or "").strip()


def _to_option(raw: Any) -> Optional[VoiceOption]:
    if not isinstance(raw, dict) or not looks_like_voice_id(raw.get("id")):
        return None
    gender = _text(raw, "gender").lower()
    raw_good_for = raw.get("good_for") or raw.get("best_for") or raw.get("best-for")
    good_for = raw_good_for if isinstance(raw_good_for, list) else []
    good_for_list = [str(item) for item in good_for if item]
    return VoiceOption(
        # An own list in DATA_DIR may still hold retired ids.
        id=current_voice_id(str(raw["id"])),
        name=_text(raw, "name") or str(raw["id"]),
        gender=gender if gender in ("female", "male") else None,
        age=_text(raw, "age"),
        accent=_text(raw, "accent"),
        description=_text(raw, "description"),
        good_for=good_for_list,
        best_for=good_for_list,
        google_voice=_text(raw, "google_voice"),
        openai_compatible_voice=_text(raw, "openai_compatible_voice"),
    )


def _read_voice_list(path: Path) -> list[VoiceOption]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.exception("Could not read the voice list %s; per-character voices are off.", path)
        return []
    entries = data.get("voices") if isinstance(data, dict) else data
    parsed = [option for raw in entries or [] if (option := _to_option(raw))]
    skipped = len(entries or []) - len(parsed)
    if skipped:
        logger.warning("Voice list %s: skipped %d entries without a valid id.", path, skipped)
    # A list holding both a retired voice and its successor keeps the first entry only.
    return list({option["id"]: option for option in reversed(parsed)}.values())[::-1]


def load_voice_catalog() -> list[VoiceOption]:
    """All voices from the voice list (cached until the file changes)."""
    path = voice_list_path()
    try:
        key = (str(path), path.stat().st_mtime_ns)
    except OSError:
        return []
    if _cache["key"] != key:
        _cache["key"] = key
        _cache["voices"] = _read_voice_list(path)
    return list(_cache["voices"])


def resolve_voice_reference(value: object, voices: list[VoiceOption]) -> Optional[str]:
    """Voice id for an id or a voice name from the list (the world builder may write names)."""
    if not isinstance(value, str) or not value.strip():
        return None
    wanted = current_voice_id(value.strip())
    for voice in voices:
        if wanted == voice["id"] or wanted.lower() == voice["name"].lower():
            return voice["id"]
    successor = successor_by_name(wanted)
    return successor if any(voice["id"] == successor for voice in voices) else None


def storable_voice_or_none(value: object) -> Optional[str]:
    """An editor's voice choice as stored: a list id or "custom:<id>"; anything else = automatic."""
    voice = str(value or "").strip()
    return voice if is_storable_voice(voice) else None
