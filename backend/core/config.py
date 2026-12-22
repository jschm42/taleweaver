import json
import logging
import os
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def get_app_version() -> str:
    try:
        path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "version.json"
        )
        with open(path) as f:
            data = json.load(f)
            v = data.get("version", "0.1.0")
            s = data.get("suffix", "")
            return f"{v}-{s}" if s else v
    except Exception:
        return "0.1.0"


logger = logging.getLogger(__name__)

# Provider name -> Settings attribute names holding its env API key, in order of precedence.
_ENV_API_KEY_ATTRS: dict[str, tuple[str, ...]] = {
    "openai": ("OPENAI_API_KEY",),
    "anthropic": ("ANTHROPIC_API_KEY",),
    "google": ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    "gemini": ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    "deepseek": ("DEEPSEEK_API_KEY",),
    "kimi": ("KIMI_API_KEY",),
    "openrouter": ("OPENROUTER_API_KEY",),
    "mistral": ("MISTRAL_API_KEY",),
    "groq": ("GROQ_API_KEY",),
    "black_forest_labs": ("BLACK_FOREST_LABS_API_KEY",),
    "lumigen": ("LUMIGEN_API_KEY",),
    "minimax": ("MINIMAX_API_KEY",),
    "opencode": ("OPENCODE_API_KEY",),
    "elevenlabs": ("ELEVENLABS_API_KEY",),
}


class TTSSettings(BaseModel):
    enabled: bool = True
    provider: str = "google"  # google, elevenlabs
    selected_model: str = "gemini-3.8-flash-tts"
    selected_voice: str = "Puck"
    elevenlabs_voice_id: str = ""
    use_vocal_tags: bool = True
    use_streaming: bool = False
    voice_list: list[str] = [
        "Zephyr",
        "Puck",
        "Charon",
        "Kore",
        "Fenrir",
        "Leda",
        "Orus",
        "Aoede",
        "Callirrhoe",
        "Autonoe",
        "Enceladus",
        "Iapetus",
        "Umbriel",
        "Algieba",
        "Despina",
        "Erinome",
        "Algenib",
        "Rasalgethi",
        "Laomedeia",
        "Achernar",
        "Alnilam",
        "Schedar",
        "Gacrux",
        "Pulcherrima",
        "Achird",
        "Zubenelgenubi",
        "Vindemiatrix",
        "Sadachbia",
        "Sadaltager",
    ]
    voice_catalog: list[dict] = []
    speech_rate: float = 1.0


class Settings(BaseSettings):
    PROJECT_NAME: str = "TaleWeaver"
    APP_VERSION: str = Field(default_factory=get_app_version)
    DATABASE_URL: str = ""
    BACKEND_PORT: int = 8000
    # Interface `taleweaver` / `python -m backend.main` listens on. Local only by default;
    # set BACKEND_HOST=0.0.0.0 to reach the dev server from other devices. Docker binds
    # through entrypoint.sh (gunicorn) and is not affected.
    BACKEND_HOST: str = "127.0.0.1"
    FRONTEND_PORT: int = 5173
    LOG_LEVEL: str = "INFO"

    # Comma-separated list of allowed host headers.
    # Default restricted to loopback + common local-dev / test hostnames;
    # explicitly set "*" for Docker-behind-nginx, or set a comma-separated list
    # (e.g. "taleweaver.example.com,www.example.com") for a public deployment
    # behind a reverse proxy that performs TLS termination.
    ALLOWED_HOSTS: str = "localhost,127.0.0.1,0.0.0.0,taleweaver,test,testserver"

    @property
    def allowed_hosts_list(self) -> list[str]:
        """Return ALLOWED_HOSTS as a list, splitting on commas."""
        return [h.strip() for h in self.ALLOWED_HOSTS.split(",") if h.strip()]

    DATA_DIR: str = "data"

    # Players' own music (docs/specs/player_music.md): may players upload audio files to
    # "My music"? Files live in DATA_DIR/music_uploads/<user id>/ and are only served through
    # signed, short-lived links. Size limit per file and storage quota per player, in MB.
    MUSIC_UPLOADS_ENABLED: bool = True
    MUSIC_UPLOAD_MAX_FILE_MB: int = 30
    MUSIC_UPLOAD_QUOTA_MB: int = 500

    # Adventure library: adventures stored unpacked in the taleweaver-adventures repository.
    # Base URL of that repository's raw content; library.json and every adventure file are
    # fetched below it. This is the built-in source "official"; admins add further sources
    # and players their own (docs/specs/adventure_library_format.md). API requests name a
    # source id, never a URL.
    ADVENTURE_LIBRARY_URL: str = (
        "https://raw.githubusercontent.com/jschm42/taleweaver-adventures/main"
    )
    # Seconds a fetched library.json is reused before it is fetched again. Every fetch is
    # pinned to the current commit of the branch, so a push is visible after at most this
    # long (plus up to a minute of GitHub API caching); the dialog's refresh skips the wait.
    ADVENTURE_LIBRARY_TTL: int = 600
    # Card library: the built-in source of Talewyrd cards and decks, with card-library.json
    # (docs/specs/card_library.md). It uses ADVENTURE_LIBRARY_TTL as well.
    CARD_LIBRARY_URL: str = "https://raw.githubusercontent.com/jschm42/taleweaver-cards/main"
    # Directory installed bundles are stored in; empty means DATA_DIR/adventures.
    ADVENTURE_DOWNLOAD_DIR: str = ""
    # Hard cap on the bytes downloaded for one adventure.
    ADVENTURE_DOWNLOAD_MAX_BYTES: int = 104857600
    ADVENTURE_LEGACY_EXAMPLES_ENABLED: bool = False
    """Temporarily re-enables the retired example import endpoints for one release cycle."""

    @property
    def adventure_download_dir(self) -> str:
        """Return the directory downloaded adventure bundles are installed into.

        Defaults to DATA_DIR/adventures. Warning: any other value takes the directory
        out of `_adventure_directories()` in backend/engine/adventures/adventure_updates.py, which
        scans DATA_DIR/adventures, so the update scanner stops seeing those bundles.
        """
        if self.ADVENTURE_DOWNLOAD_DIR:
            return self.ADVENTURE_DOWNLOAD_DIR
        return os.path.join(self.DATA_DIR, "adventures")

    # When set, LLM debug logs are written here (recommended: outside DATA_DIR).
    # When unset (default), logs are written to DATA_DIR/logs — in that case
    # the SafeStaticFiles mount blocks access to .jsonl files via HTTP.
    LLM_LOG_DIR: Optional[str] = None
    # Master switch for the JSONL LLM telemetry log. Persists every LLM
    # round-trip (system_prompt, user_prompt, raw response, token usage) to
    # disk — must be opted in explicitly. Default off.
    LLM_TELEMETRY_ENABLED: bool = False
    SESSION_EMPTY_DIR_CLEANUP_DAYS: int = 7

    VISUAL_TIMEOUT: int = 300
    INTELLIGENCE_TIMEOUT: int = 60
    STREAM_CHUNK_TIMEOUT: float = 12.0
    STREAM_INITIAL_TIMEOUT: float = 40.0
    WORLDBUILDING_TIMEOUT: int = 600
    TTS_TIMEOUT_SECONDS: int = 120

    # Public base URL used for OAuth/OIDC issuer, resource, and redirect metadata.
    # Required when running behind a reverse proxy that changes scheme/host.
    PUBLIC_BASE_URL: str = ""
    TTS_TIMEOUT_PER_1K_CHARS: int = 20
    TTS_TIMEOUT_MAX_SECONDS: int = 300
    TTS_REQUEST_MIN_INTERVAL_MS: int = 650
    TTS_RATE_LIMIT_MAX_RETRIES: int = 5
    TTS_RATE_LIMIT_BASE_DELAY_SECONDS: float = 2.0
    TTS_RATE_LIMIT_MAX_DELAY_SECONDS: float = 30.0
    TTS_RATE_LIMIT_JITTER_MIN: float = 0.9
    TTS_RATE_LIMIT_JITTER_MAX: float = 1.15

    # SSRF: allow private/loopback hosts in user-supplied URLs (Ollama, Automatic1111, etc.)
    # Default False rejects calls to 127.0.0.1, ::1, RFC1918 ranges, link-local, etc.
    ALLOW_PRIVATE_NETWORK_MODELS: bool = True

    # setup-root hardening: allow the bootstrap endpoint to be reached from
    # non-loopback addresses. Must be explicitly enabled; defaults to False.
    ALLOW_REMOTE_SETUP: bool = False

    # Toggle Strict-Transport-Security header (production deployments should
    # leave this on; development behind plain HTTP may want to disable it to
    # avoid browsers caching the HSTS directive locally).
    ENABLE_HSTS: bool = True

    # Hard upper bound on number of scenes before AI validation is skipped.
    # Larger adventures overflow typical LLM context windows and incur
    # disproportionate cost. Structural validation always runs regardless.
    # Only relevant for the manual "Run full validation" button in the
    # editor's Validation tab; structural-only saves are never affected.
    MAX_AI_VALIDATION_SCENES: int = 50

    # Validation panel limits.
    # Per-user rate limit on POST /editor/validate (covers both modes).
    VALIDATION_RATE_LIMIT_MAX: int = 5
    VALIDATION_RATE_LIMIT_WINDOW_SECONDS: int = 60

    # Hard wall-clock cap on a single AI fix-suggestion round. Even if the
    # upstream provider hangs past its own request_timeout, this watchdog
    # returns control to the client so we can show a clean inline retry.
    # Slow providers (Deepseek, large-context reasoning models) regularly
    # need more than 30s for a non-trivial suggestion, so the default is
    # intentionally generous. The client also gets a 200 with a clean error
    # message on timeout so the user can retry without losing modal state.
    AI_FIX_SUGGEST_TIMEOUT_SECONDS: float = 90.0

    # Provider/model used as a fallback when the user's configured
    # complex_model_provider times out or errors. Empty string disables
    # the fallback and surfaces the original error to the caller.
    AI_FIX_FALLBACK_PROVIDER: str = "openai"
    AI_FIX_FALLBACK_MODEL: str = "gpt-4o-mini"

    # Maximum number of HTTPS scheme bytes accepted in user-supplied URLs.
    MAX_PROVIDER_URL_LENGTH: int = 512

    @model_validator(mode="before")
    @classmethod
    def normalize_data_dir(cls, values):
        if isinstance(values, dict):
            data_dir = values.get("DATA_DIR")
            if not isinstance(data_dir, str) or not data_dir.strip():
                values["DATA_DIR"] = "data"
        return values

    @model_validator(mode="after")
    def assemble_db_url(self) -> "Settings":
        if not self.DATABASE_URL:
            # Construct default path in data dir
            self.DATABASE_URL = f"sqlite+aiosqlite:///./{self.DATA_DIR}/taleweaver.db"
        return self

    # ENCRYPTION_KEY MUST be set; we no longer silently fall back to an
    # ephemeral key. Generate one with `python scripts/generate_fernet_key.py`.
    ENCRYPTION_KEY: Optional[str] = None
    SECRET_KEY: Optional[str] = None

    # API Keys from Environment (Optional)
    # These take precedence over database-stored keys
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None
    GOOGLE_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    OPENROUTER_API_KEY: Optional[str] = None
    DEEPSEEK_API_KEY: Optional[str] = None
    KIMI_API_KEY: Optional[str] = None
    KIMI_API_BASE: str = "https://api.moonshot.ai/v1"
    OPENCODE_API_KEY: Optional[str] = None
    OPENCODE_API_BASE: str = "https://opencode.ai/zen/v1"
    MISTRAL_API_KEY: Optional[str] = None
    GROQ_API_KEY: Optional[str] = None
    BLACK_FOREST_LABS_API_KEY: Optional[str] = None
    LUMIGEN_API_KEY: Optional[str] = None
    MINIMAX_API_KEY: Optional[str] = None
    MINIMAX_API_BASE: str = "https://api.minimax.io/v1"
    ELEVENLABS_API_KEY: Optional[str] = None

    # Debug / Development
    TALEWEAVER_DEBUG_ENABLED: bool = False

    # Optional Ollama context window size (num_ctx). Unset = Ollama model default.
    OLLAMA_NUM_CTX: Optional[int] = None

    # Password Policy
    # When True (default), passwords require >= 10 characters, lower, upper, digit, and special char.
    # When False (local dev only), passwords require >= 4 characters without complexity checks.
    STRICT_PASSWORD_POLICY: bool = True

    def get_env_api_key(self, provider: str) -> Optional[str]:
        """Returns the API key for a provider if set in environment variables."""
        attrs = _ENV_API_KEY_ATTRS.get(provider.lower(), ())
        for attr in attrs:
            value = getattr(self, attr)
            if value:
                return value
        # Mirror the old `a or b` semantics: the last attribute's value is
        # returned even when falsy (e.g. "" stays "", None stays None).
        return getattr(self, attrs[-1]) if attrs else None

    # Resolve .env against the project root so loading does not depend on the CWD
    model_config = {"env_file": PROJECT_ROOT / ".env", "extra": "ignore"}


settings = Settings()
print(
    f"DEBUG: TaleWeaver Debug Mode: {'ENABLED' if settings.TALEWEAVER_DEBUG_ENABLED else 'DISABLED'}"
)
logger.info(
    f"TaleWeaver Debug Mode: {'ENABLED' if settings.TALEWEAVER_DEBUG_ENABLED else 'DISABLED'}"
)
