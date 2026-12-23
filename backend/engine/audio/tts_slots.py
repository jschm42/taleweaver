"""Two speech slots: Game Master narration and character dialogue.

The admin settings (``ServerSettings.tts_settings``) hold the narration setup at the top level;
``dialogue`` holds the speech fields for spoken lines (protagonist and NPC lines) while
``use_separate_dialogue`` is on. A session may override either slot from the in-game Sound tab
(``SessionState.entity_states[TTS_SLOTS_KEY]``): the player's values win over the admin setup,
missing fields fall back to it. Server keys, the OpenAI-compatible server URL and the playback
switches (``enabled``, ``auto_speak``, ``speech_rate``) always come from the admin settings.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final, Optional

from backend.engine.audio.browser_tts import (
    is_browser_provider,
    normalize_browser_voices,
    uses_vocal_tags,
)
from backend.engine.audio.voice_provider_map import ELEVENLABS_PROVIDER

NARRATION_SLOT: Final = "narration"
DIALOGUE_SLOT: Final = "dialogue"
TTS_SLOTS: Final = (NARRATION_SLOT, DIALOGUE_SLOT)

# Speech fields of one slot: the admin dialogue block and the in-game override use the same set.
# Server-wide values (keys, custom_openai_url, enabled, auto_speak, speech_rate) are not in it.
TTS_SLOT_FIELDS: Final = (
    "provider",
    "selected_model",
    "selected_voice",
    "elevenlabs_voice_id",
    "custom_openai_voice",
    "custom_openai_format",
    "custom_openai_instructions",
    "browser_voice",
    "browser_character_voices",
    "use_vocal_tags",
    "use_streaming",
)
_PROVIDER_IDS: Final = frozenset(("google", "elevenlabs", "custom_openai", "browser"))
_TEXT_FIELDS: Final = (
    "selected_model",
    "selected_voice",
    "elevenlabs_voice_id",
    "custom_openai_voice",
    "custom_openai_instructions",
    "browser_voice",
)
_FORMATS: Final = ("mp3", "wav", "pcm")
_MAX_TEXT_CHARS: Final = 2000


def slot_name(value: Any) -> str:
    """The slot of a request; unknown or missing values count as narration."""
    return DIALOGUE_SLOT if str(value or "").strip().lower() == DIALOGUE_SLOT else NARRATION_SLOT


def separate_dialogue(tts_settings: Optional[Mapping[str, Any]]) -> bool:
    """Whether the dialogue slot has its own admin setup instead of using the narration one."""
    return bool((tts_settings or {}).get("use_separate_dialogue"))


def _clean_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "1", "yes", "on")


def _clean_provider(value: Any) -> str:
    provider = str(value or "").strip().lower()
    return provider if provider in _PROVIDER_IDS else ""


def _clean_slot_field(key: str, value: Any) -> Any:
    if key == "provider":
        return _clean_provider(value)
    if key in _TEXT_FIELDS:
        return str(value or "").strip()[:_MAX_TEXT_CHARS]
    if key in ("use_vocal_tags", "use_streaming"):
        return _clean_bool(value)
    if key == "custom_openai_format":
        fmt = str(value or "").strip().lower()
        return fmt if fmt in _FORMATS else "mp3"
    raw_names = value if isinstance(value, list) else []
    cleaned = {"browser_voice": "", "browser_character_voices": raw_names}
    normalize_browser_voices(cleaned)
    return cleaned["browser_character_voices"]


def clean_slot_values(raw: Any) -> dict[str, Any]:
    """The speech fields of ``raw``; unknown keys, bad values and empty providers are dropped."""
    if not isinstance(raw, Mapping):
        return {}
    cleaned: dict[str, Any] = {}
    for key in TTS_SLOT_FIELDS:
        if key not in raw:
            continue
        value = _clean_slot_field(key, raw[key])
        if value == "" and key == "provider":
            continue
        cleaned[key] = value
    return cleaned


def clean_slot_overrides(raw: Any) -> dict[str, dict[str, Any]]:
    """Per-slot overrides of a session, without unknown keys, bad values or empty slots."""
    if not isinstance(raw, Mapping):
        return {}
    cleaned: dict[str, dict[str, Any]] = {}
    for slot in TTS_SLOTS:
        values = clean_slot_values(raw.get(slot))
        if values:
            cleaned[slot] = values
    return cleaned


def slot_profile(
    tts_settings: Optional[Mapping[str, Any]], slot: str = NARRATION_SLOT
) -> dict[str, Any]:
    """The admin setup of ``slot``: the base settings, with the dialogue block while separate."""
    settings = dict(tts_settings or {})
    dialogue = settings.pop("dialogue", None)
    settings.pop("use_separate_dialogue", None)
    if slot_name(slot) != DIALOGUE_SLOT or not separate_dialogue(tts_settings):
        return settings
    return {**settings, **clean_slot_values(dialogue)}


def merge_slot_override(
    profile: Mapping[str, Any], override: Optional[Mapping[str, Any]]
) -> dict[str, Any]:
    """The admin setup of a slot with the session's overridden fields on top."""
    return {**profile, **clean_slot_values(override)}


def slot_uses_vocal_tags(profile: Mapping[str, Any]) -> bool:
    """Whether the slot's provider renders audio tags (browser voices never do)."""
    return uses_vocal_tags(
        {"provider": profile.get("provider"), "use_vocal_tags": profile.get("use_vocal_tags", True)}
    )


def prompt_vocal_direction(tts_settings: Optional[Mapping[str, Any]]) -> tuple[str, bool]:
    """Provider and tag switch for the narration prompt's vocal-direction rule.

    The narrator writes narration and dialogue lines both, so tags are asked for when either
    slot renders them; the request path strips them per slot when its provider cannot use them.
    """
    narration = slot_profile(tts_settings, NARRATION_SLOT)
    narration_provider = str(narration.get("provider") or "google").lower()
    if slot_uses_vocal_tags(narration):
        return narration_provider, True
    dialogue = slot_profile(tts_settings, DIALOGUE_SLOT)
    if slot_uses_vocal_tags(dialogue):
        return str(dialogue.get("provider") or "google").lower(), True
    return narration_provider, False


def slot_summaries(tts_settings: Optional[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """What the clients need per slot: provider, browser speech, streaming and audio tags."""
    summaries: dict[str, dict[str, Any]] = {}
    for slot in TTS_SLOTS:
        profile = slot_profile(tts_settings, slot)
        provider = str(profile.get("provider") or "google").lower()
        summaries[slot] = {
            "provider": provider,
            "browser": is_browser_provider(provider),
            "streaming": provider == ELEVENLABS_PROVIDER,
            "vocal_tags": slot_uses_vocal_tags(profile),
        }
    return summaries
