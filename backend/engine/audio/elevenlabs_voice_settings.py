"""The server-wide ElevenLabs voice parameters (Admin -> Speech) and what each model accepts.

They are stored once in ``tts_settings["elevenlabs_voice_settings"]`` and apply to every ElevenLabs
request of both speech slots. The defaults send exactly what TaleWeaver always sent.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final, Optional

from pydantic import BaseModel, Field, ValidationError

VOICE_SETTINGS_KEY: Final = "elevenlabs_voice_settings"
_V3_PREFIX: Final = "eleven_v3"
_V4_PREFIX: Final = "eleven_v4"


class ElevenLabsVoiceSettings(BaseModel):
    stability: float = Field(default=0.5, ge=0.0, le=1.0)
    similarity_boost: float = Field(default=0.75, ge=0.0, le=1.0)
    # None leaves the choice to ElevenLabs; only professional clones on v4 models use it.
    clone_strength: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    style: float = Field(default=0.0, ge=0.0, le=1.0)
    speed: float = Field(default=1.0, ge=0.7, le=1.2)
    use_speaker_boost: bool = True


def normalize_voice_settings(raw: Any) -> dict[str, Any]:
    """Complete voice parameters; missing and invalid values fall back to their default."""
    values = dict(raw) if isinstance(raw, Mapping) else {}
    try:
        return ElevenLabsVoiceSettings(**values).model_dump()
    except ValidationError as exc:
        invalid = {error["loc"][0] for error in exc.errors()}
    valid = {key: value for key, value in values.items() if key not in invalid}
    return ElevenLabsVoiceSettings(**valid).model_dump()


def request_voice_settings(raw: Any, model_id: str) -> dict[str, Any]:
    """The ``voice_settings`` of one request: only what ``model_id`` supports.

    Style, speed and speaker boost are left out at their default, so untouched settings do not
    change the request.
    """
    values = normalize_voice_settings(raw)
    sent = {key: values[key] for key in ("stability", "similarity_boost")}
    if model_id.startswith(_V3_PREFIX):
        # v3 accepts only 0.0, 0.5 or 1.0 for stability.
        sent["stability"] = round(sent["stability"] * 2) / 2
        return sent
    if model_id.startswith(_V4_PREFIX):
        if values["clone_strength"] is not None:
            sent["clone_strength"] = values["clone_strength"]
        return sent
    defaults = ElevenLabsVoiceSettings().model_dump()
    for key in ("style", "speed", "use_speaker_boost"):
        if values[key] != defaults[key]:
            sent[key] = values[key]
    return sent
