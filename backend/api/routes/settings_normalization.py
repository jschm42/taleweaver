"""Normalization of persisted LLM, TTS and text-to-image user settings.

Older settings payloads used shared keys (`preferred_provider`, `max_tokens`, ...);
these helpers fill per-model keys from those legacy values and apply defaults.
"""

from __future__ import annotations

from typing import Any, Optional

from backend.core.comfyui import ComfySettings
from backend.core.llm_timeouts import LLM_PASSES
from backend.core.tts_voices import GOOGLE_TTS_VOICE_CATALOG, GOOGLE_TTS_VOICE_LIST
from backend.engine.audio.browser_tts import normalize_browser_voices
from backend.engine.audio.elevenlabs_voice_settings import (
    VOICE_SETTINGS_KEY,
    normalize_voice_settings,
)
from backend.engine.audio.retired_voices import current_voice_id
from backend.engine.audio.tts_slots import TTS_SLOT_FIELDS

DEFAULT_SMALL_MAX_TOKENS = 12288
DEFAULT_COMPLEX_MAX_TOKENS = 24576
DEFAULT_GENERATOR_MAX_TOKENS = 32768

SUPPORTED_TTS_MODELS = {
    "gemini-3.8-flash-tts",
    "gemini-3.8-flash-lite-tts",
}

TTS_MODEL_ALIASES = {
    # Legacy aliases for backward compatibility
    "gemini-2.5-flash-preview-tts": "gemini-3.8-flash-tts",
    "gemini-2.5-flash-tts-preview": "gemini-3.8-flash-tts",
    "gemini-2.5-flash-tts": "gemini-3.8-flash-tts",
    "gemini-3.1-flash-tts-preview": "gemini-3.8-flash-tts",
}

PLAY_AGENT_PERSONALITIES = ("casual", "bureaucrat", "powerplayer", "custom")
_LEGACY_PERSONALITIES = {"bürokrat": "bureaucrat", "buerokrat": "bureaucrat"}
_CUSTOM_OPENAI_DEFAULTS = {
    "custom_openai_url": "",
    "custom_openai_timeout": 300,
    "custom_openai_response_format": "prompt",
    "small_custom_openai_url": "",
    "small_custom_openai_timeout": 300,
    "small_custom_openai_response_format": "prompt",
    "complex_custom_openai_url": "",
    "complex_custom_openai_timeout": 300,
    "complex_custom_openai_response_format": "prompt",
    "generator_custom_openai_url": "",
    "generator_custom_openai_timeout": 300,
    "generator_custom_openai_response_format": "prompt",
    "play_agent_custom_openai_url": "",
    "play_agent_custom_openai_timeout": 300,
    "play_agent_custom_openai_response_format": "prompt",
    "compression_custom_openai_url": "",
    "compression_custom_openai_timeout": 300,
    "compression_custom_openai_response_format": "prompt",
}

_LLM_FALLBACK: dict[str, Any] = {
    **_CUSTOM_OPENAI_DEFAULTS,
    "small_model": "",
    "small_model_provider": "openai",
    "small_max_tokens": DEFAULT_SMALL_MAX_TOKENS,
    "small_enable_thinking": False,
    "small_max_thinking_tokens": 1024,
    "small_openrouter_provider": "",
    "complex_model": "",
    "complex_model_provider": "openai",
    "complex_max_tokens": DEFAULT_COMPLEX_MAX_TOKENS,
    "complex_enable_thinking": False,
    "complex_max_thinking_tokens": 2048,
    "complex_openrouter_provider": "",
    "generator_model": "",
    "generator_model_provider": "openai",
    "generator_max_tokens": DEFAULT_GENERATOR_MAX_TOKENS,
    "generator_enable_thinking": False,
    "generator_max_thinking_tokens": 2048,
    "generator_openrouter_provider": "",
    "play_agent_model": "",
    "play_agent_model_provider": "openai",
    "play_agent_monkey_mode": False,
    "play_agent_allow_walkthrough": True,
    "play_agent_step_by_step": False,
    "play_agent_openrouter_provider": "",
    "play_agent_personality": "casual",
    "play_agent_custom_personality": "",
    "compression_model": "",
    "compression_model_provider": "openai",
    "compression_max_tokens": 4096,
    "compression_openrouter_provider": "",
    "turns_before_compacting": 10,
    "enable_history_compression": True,
    "preferred_provider": "openai",  # Legacy/Default
    "openrouter_provider": "",
    "ollama_url": "http://localhost:11434",
    "minimax_url": "https://api.minimax.chat/v1",
}

# (key, legacy source keys tried in order, default) for keys missing from stored settings.
# Order matters: later entries may read values filled in by earlier ones.
_LLM_DERIVED_DEFAULTS: tuple[tuple[str, tuple[str, ...], Any], ...] = (
    ("small_model_provider", ("preferred_provider",), "openai"),
    ("complex_model_provider", ("preferred_provider",), "openai"),
    ("generator_model_provider", ("complex_model_provider",), "openai"),
    (
        "play_agent_model_provider",
        ("small_model_provider", "complex_model_provider", "preferred_provider"),
        "openai",
    ),
    ("small_openrouter_provider", ("openrouter_provider",), ""),
    ("complex_openrouter_provider", ("small_openrouter_provider", "openrouter_provider"), ""),
    ("generator_openrouter_provider", ("complex_openrouter_provider", "openrouter_provider"), ""),
    ("play_agent_openrouter_provider", ("small_openrouter_provider", "openrouter_provider"), ""),
    ("openrouter_provider", ("small_openrouter_provider",), ""),
    ("small_max_tokens", ("max_tokens",), DEFAULT_SMALL_MAX_TOKENS),
    ("complex_max_tokens", ("max_tokens",), DEFAULT_COMPLEX_MAX_TOKENS),
    ("generator_max_tokens", ("max_tokens",), DEFAULT_GENERATOR_MAX_TOKENS),
    ("small_enable_thinking", ("enable_thinking",), False),
    ("small_max_thinking_tokens", ("max_thinking_tokens",), 1024),
    ("complex_enable_thinking", ("enable_thinking",), False),
    ("complex_max_thinking_tokens", ("max_thinking_tokens",), 1024),
    ("generator_enable_thinking", ("enable_thinking",), False),
    ("generator_max_thinking_tokens", ("max_thinking_tokens",), 1024),
)

# Compression defaults depend on the small model after the small/complex fallback.
_COMPRESSION_DERIVED_DEFAULTS: tuple[tuple[str, tuple[str, ...], Any], ...] = (
    ("compression_model_provider", ("small_model_provider",), "openai"),
    ("compression_openrouter_provider", ("small_openrouter_provider",), ""),
    ("compression_max_tokens", (), 4096),
    ("compression_model", (), ""),
)

_FULL_MODEL_FIELDS = (
    "model",
    "model_provider",
    "max_tokens",
    "enable_thinking",
    "max_thinking_tokens",
)
_LLM_PASS_PREFIXES = LLM_PASSES


def normalize_openrouter_model(model: Optional[str]) -> Optional[str]:
    """Strip provider prefixes from models stored for OpenRouter."""
    if not isinstance(model, str):
        return model

    normalized = model.strip()
    if not normalized:
        return normalized

    if normalized.lower().startswith("openrouter/"):
        return normalized[len("openrouter/") :].strip()

    return normalized


def _apply_derived_defaults(
    normalized: dict[str, Any], rules: tuple[tuple[str, tuple[str, ...], Any], ...]
) -> None:
    for key, sources, default in rules:
        if key in normalized:
            continue
        values = (normalized.get(source) for source in sources)
        normalized[key] = next((value for value in values if value), default)


def _copy_model_fields(
    normalized: dict[str, Any], source: str, target: str, fields: tuple[str, ...]
) -> None:
    for field in fields:
        normalized[f"{target}_{field}"] = normalized.get(f"{source}_{field}")


def _apply_model_fallbacks(normalized: dict[str, Any]) -> None:
    """Fills missing small/complex/generator/play-agent models from their siblings."""
    small_model = normalized.get("small_model")
    complex_model = normalized.get("complex_model")
    if small_model and not complex_model:
        _copy_model_fields(normalized, "small", "complex", _FULL_MODEL_FIELDS)
    elif complex_model and not small_model:
        # The small model keeps its own thinking budget.
        _copy_model_fields(normalized, "complex", "small", _FULL_MODEL_FIELDS[:4])

    if not normalized.get("generator_model") and normalized.get("complex_model"):
        _copy_model_fields(normalized, "complex", "generator", _FULL_MODEL_FIELDS)

    if not normalized.get("play_agent_model") and normalized.get("small_model"):
        _copy_model_fields(normalized, "small", "play_agent", ("model", "model_provider"))


def _normalize_personality(value: Any) -> str:
    if not value:
        return "casual"
    personality = str(value).strip().lower()
    personality = _LEGACY_PERSONALITIES.get(personality, personality)
    return personality if personality in PLAY_AGENT_PERSONALITIES else "casual"


def _apply_play_agent_options(normalized: dict[str, Any]) -> None:
    normalized.setdefault("play_agent_monkey_mode", False)
    normalized["play_agent_allow_walkthrough"] = bool(
        normalized.get("play_agent_allow_walkthrough", True)
    )
    normalized["play_agent_step_by_step"] = bool(normalized.get("play_agent_step_by_step", False))
    normalized["play_agent_personality"] = _normalize_personality(
        normalized.get("play_agent_personality")
    )
    normalized["play_agent_custom_personality"] = str(
        normalized.get("play_agent_custom_personality", "")
    )


def _apply_history_options(normalized: dict[str, Any]) -> None:
    if "turns_before_compacting" not in normalized:
        normalized["turns_before_compacting"] = normalized.get("default_max_memory_turns", 10)
    try:
        turns = int(normalized["turns_before_compacting"])
        normalized["turns_before_compacting"] = max(1, min(100, turns))
    except (ValueError, TypeError):
        normalized["turns_before_compacting"] = 10

    if "enable_history_compression" not in normalized:
        normalized["enable_history_compression"] = normalized.get("enable_compacting", True)
    normalized["enable_history_compression"] = bool(normalized["enable_history_compression"])


def _apply_openrouter_models(normalized: dict[str, Any], prefixes: tuple[str, ...]) -> None:
    for prefix in prefixes:
        if normalized.get(f"{prefix}_model_provider") == "openrouter":
            model_key = f"{prefix}_model"
            normalized[model_key] = normalize_openrouter_model(normalized.get(model_key))


def _inherit_custom_openai_options(normalized: dict[str, Any], stored: dict[str, Any]) -> None:
    """Passes without their own endpoint timeout or response format use the shared value."""
    for prefix in _LLM_PASS_PREFIXES:
        for option in ("custom_openai_timeout", "custom_openai_response_format"):
            if not stored.get(f"{prefix}_{option}"):
                normalized[f"{prefix}_{option}"] = normalized[option]


def normalize_llm_settings(llm_settings: Optional[dict]) -> dict:
    """Return LLM settings with separate providers, tokens and thinking modes."""
    if not llm_settings:
        return {**_LLM_FALLBACK, **{f"{prefix}_request_timeout": None for prefix in LLM_PASSES}}

    normalized = {**_CUSTOM_OPENAI_DEFAULTS, **llm_settings}
    _inherit_custom_openai_options(normalized, llm_settings)
    for prefix in _LLM_PASS_PREFIXES:
        normalized.setdefault(f"{prefix}_request_timeout", None)
    _apply_derived_defaults(normalized, _LLM_DERIVED_DEFAULTS)
    _apply_model_fallbacks(normalized)
    _apply_play_agent_options(normalized)
    _apply_derived_defaults(normalized, _COMPRESSION_DERIVED_DEFAULTS)
    _apply_history_options(normalized)
    _apply_openrouter_models(normalized, _LLM_PASS_PREFIXES)
    return normalized


def _tts_slot_fallback() -> dict[str, Any]:
    """Defaults of one speech setup (the narration slot, or the dialogue slot)."""
    return {
        "provider": "google",
        "selected_model": "gemini-3.8-flash-tts",
        "selected_voice": "Puck",
        "elevenlabs_voice_id": "",
        # OpenAI-compatible speech server (provider "custom_openai"); the model is selected_model.
        "custom_openai_url": "",
        "custom_openai_voice": "",
        "custom_openai_format": "mp3",
        "custom_openai_instructions": "",
        # Browser speech (provider "browser"): voice names, empty = automatic choice.
        "browser_voice": "",
        "browser_character_voices": [],
        "use_vocal_tags": True,
        "use_streaming": False,
    }


def _tts_fallback() -> dict[str, Any]:
    slot = _tts_slot_fallback()
    dialogue_source = _tts_slot_fallback()
    return {
        "enabled": False,
        **slot,
        # The dialogue setup is stored apart from the narration one (see engine/audio/tts_slots).
        "use_separate_dialogue": False,
        "dialogue": {key: dialogue_source[key] for key in TTS_SLOT_FIELDS},
        "voice_list": list(GOOGLE_TTS_VOICE_LIST),
        "voice_catalog": [dict(entry) for entry in GOOGLE_TTS_VOICE_CATALOG],
        # Speech starts on its own for players when TTS is configured (they can switch it off).
        "auto_speak": True,
        "speech_rate": 1.0,
        # Shared by both slots.
        VOICE_SETTINGS_KEY: normalize_voice_settings(None),
    }


def _apply_legacy_tts_model(normalized: dict[str, Any]) -> None:
    """Accepts historical/alternate model keys to avoid silently resetting the selection."""
    if "selected_model" not in normalized:
        legacy_keys = ("model", "tts_model", "single_voice_model", "single_voice_tts_model")
        legacy = next((normalized.get(k) for k in legacy_keys if normalized.get(k)), None)
        if legacy:
            normalized["selected_model"] = legacy

    selected_model = str(normalized.get("selected_model") or "").strip()
    if selected_model in TTS_MODEL_ALIASES:
        normalized["selected_model"] = TTS_MODEL_ALIASES[selected_model]


def _apply_openai_compatible_defaults(normalized: dict[str, Any], fallback: dict[str, Any]) -> None:
    for key in ("custom_openai_url", "custom_openai_voice", "custom_openai_instructions"):
        normalized[key] = str(normalized.get(key) or fallback[key]).strip()
    fmt = str(normalized.get("custom_openai_format") or "").lower()
    normalized["custom_openai_format"] = fmt if fmt in ("mp3", "wav", "pcm") else "mp3"


def _normalize_tts_slot(raw: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
    """One speech setup: legacy model aliases, OpenAI-compatible defaults, browser voices, flags."""
    slot = dict(raw)
    _apply_legacy_tts_model(slot)
    slot["provider"] = slot.get("provider") or "google"
    slot["elevenlabs_voice_id"] = current_voice_id(slot.get("elevenlabs_voice_id") or "")
    _apply_openai_compatible_defaults(slot, fallback)
    normalize_browser_voices(slot)

    # Only fill flags that are missing entirely; explicit False values must survive.
    slot.pop("use_text_chunking", None)  # retired: speech is split per speaker line
    for key in ("use_vocal_tags", "use_streaming"):
        slot.setdefault(key, fallback[key])

    unsupported_google_model = (
        slot.get("provider") == "google" and slot.get("selected_model") not in SUPPORTED_TTS_MODELS
    )
    if "selected_model" not in slot or unsupported_google_model:
        slot["selected_model"] = fallback["selected_model"]
    slot.setdefault("selected_voice", fallback["selected_voice"])
    return slot


def _normalize_dialogue_slot(
    normalized: dict[str, Any], fallback: dict[str, Any]
) -> dict[str, Any]:
    """The dialogue setup; fields it does not set inherit the narration setup."""
    source = normalized.get("dialogue")
    inherited = {key: normalized[key] for key in TTS_SLOT_FIELDS if key in normalized}
    merged = {**inherited, **(source if isinstance(source, dict) else {})}
    slot = _normalize_tts_slot(merged, fallback)
    return {key: slot[key] for key in TTS_SLOT_FIELDS}


def normalize_tts_settings(tts_settings: Optional[dict]) -> dict:
    """Return TTS settings with voice list, selected voice, style context and the dialogue slot."""
    fallback = _tts_fallback()
    if not tts_settings:
        return fallback

    slot_fallback = _tts_slot_fallback()
    normalized = dict(tts_settings)
    # The top-level keys are the narration (Game Master) setup.
    normalized.update(_normalize_tts_slot(normalized, slot_fallback))
    normalized["dialogue"] = _normalize_dialogue_slot(normalized, slot_fallback)

    # Only fill flags that are missing entirely; explicit False values must survive.
    normalized.pop("use_text_chunking", None)  # retired: speech is split per speaker line
    for key in ("auto_speak", "enabled", "use_separate_dialogue"):
        normalized.setdefault(key, fallback[key])

    # Always ensure the full list is available
    normalized["voice_list"] = fallback["voice_list"]
    normalized["voice_catalog"] = fallback["voice_catalog"]
    normalized.setdefault("speech_rate", fallback["speech_rate"])
    normalized[VOICE_SETTINGS_KEY] = normalize_voice_settings(normalized.get(VOICE_SETTINGS_KEY))
    return normalized


_T2I_FALLBACK: dict[str, Any] = {
    **ComfySettings().model_dump(),
    "simple_model": "",
    "simple_model_provider": "openai",
    "advanced_model": "",
    "advanced_model_provider": "openai",
    "provider": "openai",  # Legacy/Default
    "ollama_url": "http://localhost:11434",
    "stable_diffusion_url": "http://127.0.0.1:7860",
    "lumigen_url": "https://127.0.0.1:7003/mcp",
    "lumigen_timeout": 300,
    "lumigen_profile": "",
    "lumigen_categories": [],
    "simple_lumigen_profile": "",
    "advanced_lumigen_profile": "",
    "simple_lumigen_categories": [],
    "advanced_lumigen_categories": [],
    "width": None,
    "height": None,
    "steps": None,
    "cfg_scale": None,
    "simple_steps": None,
    "simple_cfg_scale": None,
    "advanced_steps": None,
    "advanced_cfg_scale": None,
    "simple_sampler_name": None,
    "simple_scheduler": None,
    "advanced_sampler_name": None,
    "advanced_scheduler": None,
    "simple_min_long_edge": None,
    "advanced_min_long_edge": None,
    "seed": None,
    "image_format": "webp",
    "image_quality": 85,
    "negative_prompt": None,
    # Model usage quality per content type
    "scene_model_quality": "advanced",
    "profile_model_quality": "advanced",
    "protagonist_model_quality": "advanced",
    "asset_model_quality": "simple",
}

_T2I_DERIVED_DEFAULTS: tuple[tuple[str, tuple[str, ...], Any], ...] = (
    ("simple_model_provider", ("provider",), "openai"),
    ("advanced_model_provider", ("provider",), "openai"),
)

# Keys filled with their fallback value when missing from stored settings.
_T2I_STATIC_DEFAULT_KEYS = (
    *ComfySettings.model_fields,
    "stable_diffusion_url",
    "ollama_url",
    "lumigen_url",
    "lumigen_timeout",
    "lumigen_profile",
    "lumigen_categories",
    "simple_lumigen_profile",
    "advanced_lumigen_profile",
    "simple_lumigen_categories",
    "advanced_lumigen_categories",
    "cfg_scale",
    "simple_steps",
    "simple_cfg_scale",
    "advanced_steps",
    "advanced_cfg_scale",
    "simple_sampler_name",
    "simple_scheduler",
    "advanced_sampler_name",
    "advanced_scheduler",
    "simple_min_long_edge",
    "advanced_min_long_edge",
    "scene_model_quality",
    "profile_model_quality",
    "protagonist_model_quality",
    "asset_model_quality",
)


def normalize_t2i_settings(t2i_settings: Optional[dict]) -> dict:
    """Return T2I settings with separate providers."""
    if not t2i_settings:
        return dict(_T2I_FALLBACK)

    normalized = dict(t2i_settings)
    _apply_derived_defaults(normalized, _T2I_DERIVED_DEFAULTS)
    for key in _T2I_STATIC_DEFAULT_KEYS:
        normalized.setdefault(key, _T2I_FALLBACK[key])
    _apply_openrouter_models(normalized, ("simple", "advanced"))
    return normalized
