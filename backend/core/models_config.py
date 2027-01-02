"""
Centralized model and provider configurations for TaleWeaver.
"""

LLM_PROVIDERS = [
    {"id": "custom_openai", "name": "OpenAI-Compatible API"},
    {"id": "openai", "name": "OpenAI"},
    {"id": "google", "name": "Google Gemini"},
    {"id": "kimi", "name": "Kimi (Moonshot)"},
    {"id": "deepseek", "name": "DeepSeek"},
    {"id": "minimax", "name": "MiniMax"},
    {"id": "opencode", "name": "OpenCode Zen"},
    {"id": "openrouter", "name": "OpenRouter"},
    {"id": "anthropic", "name": "Anthropic"},
    {"id": "ollama", "name": "Ollama (Local)"},
]

IMAGE_PROVIDERS = [
    {"id": "openai", "name": "OpenAI"},
    {"id": "openrouter", "name": "OpenRouter (Various)"},
    {"id": "black_forest_labs", "name": "Black Forest Labs"},
    {"id": "google", "name": "Google Gemini"},
    {"id": "ollama", "name": "Ollama (Local)"},
    {"id": "stable_diffusion", "name": "Stable Diffusion (Local)"},
    {"id": "comfyui", "name": "ComfyUI (Local, Experimental)"},
    {"id": "lumigen", "name": "Lumigen MCP"},
]

TTS_PROVIDERS = [
    {"id": "google", "name": "Google Cloud TTS"},
    {"id": "elevenlabs", "name": "ElevenLabs"},
    {"id": "custom_openai", "name": "OpenAI-Compatible API"},
    {"id": "browser", "name": "Browser Voice (free, local)"},
]

AUDIO_PROVIDERS = [
    {"id": "comfyui", "name": "ComfyUI (Local, Experimental)"},
    {"id": "lyria", "name": "Google Lyria"},
    {"id": "suno", "name": "Suno MCP"},
    {"id": "elevenlabs", "name": "ElevenLabs Music"},
]

PREDEFINED_LLM_MODELS = {
    "custom_openai": [],
    "openai": ["gpt-5.4-mini", "gpt-5.3", "gpt-5.4", "gpt-5.5"],
    "google": ["gemini-3.1-pro-preview", "gemini-2.5-flash"],
    "kimi": ["moonshot-v1-8k", "moonshot-v1-32k", "moonshot-v1-128k", "kimi-k2.6", "kimi-k2.5"],
    "deepseek": ["deepseek-flash", "deepseek-v4-pro"],
    "minimax": ["MiniMax-M2.7", "MiniMax-M2.7-highspeed", "MiniMax-M3"],
    "opencode": [
        "claude-sonnet-4-6",
        "claude-haiku-4-5",
        "deepseek-v4.1-flash",
        "gemini-3.6-flash",
        "gpt-6-sol",
    ],
    "openrouter": [
        "anthropic/claude-haiku-5.5",
        "anthropic/claude-sonnet-5.6",
        "deepseek/deepseek-v4.1-flash-1214",
    ],
    "anthropic": ["claude-haiku-4-5", "claude-sonnet-4-6", "claude-opus-4-7"],
    "ollama": ["llama3.2", "qwen2.5", "mistral", "phi3"],
}

PREDEFINED_IMAGE_MODELS = {
    "openai": ["gpt-image-1-mini", "gpt-image-1.5", "gpt-image-2"],
    "openrouter": [
        "black-forest-labs/flux.2-klein-4b",
        "sourceful/riverflow-v2-fast",
        "openai/gpt-5.4-image-2",
        "google/gemini-3.1-flash-image",
        "openai/gpt-5-image-mini",
    ],
    "black_forest_labs": [
        "flux-3-image",
        "flux-3-image-klein",
        "flux-2-klein-4b",
        "flux-2-klein-9b",
        "flux-dev",
        "flux-pro",
        "flux-pro-1.1",
        "flux-2-flex",
        "flux-2-pro",
        "flux-2-max",
    ],
    "google": [
        "gemini-3.1-flash-image-preview",
        "gemini-2.5-flash-image",
        "imagen-4.0-fast-generate-001",
        "imagen-4.0-generate-001",
    ],
    "ollama": ["x/flux2-klein", "stable-diffusion-v1-5"],
    "stable_diffusion": ["default"],
    "comfyui": [],
    "lumigen": [],
}

PREDEFINED_TTS_MODELS = {
    "google": [
        {"id": "gemini-3.8-flash-tts", "name": "Gemini 3.8 Flash TTS"},
        {"id": "gemini-3.8-flash-lite-tts", "name": "Gemini 3.8 Flash Lite TTS"},
    ],
    "elevenlabs": [
        {"id": "eleven_v4", "name": "Eleven v4"},
        {"id": "eleven_v4_turbo", "name": "Eleven v4 Turbo"},
        {"id": "eleven_v3", "name": "Eleven v3"},
        {"id": "eleven_multilingual_v2", "name": "Multilingual v2"},
        {"id": "eleven_flash_v2_5", "name": "Flash v2.5"},
        {"id": "eleven_flash_v2", "name": "Flash v2"},
    ],
}
