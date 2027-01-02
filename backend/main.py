import asyncio
import logging
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response

# Import all models so SQLAlchemy metadata registers them before create_all
import backend.models.adventure_template
import backend.models.avatar
import backend.models.card_duel
import backend.models.character_chat
import backend.models.chat
import backend.models.external_identity
import backend.models.game_session
import backend.models.mcp_token
import backend.models.oauth_client
import backend.models.oauth_key
import backend.models.oauth_session
import backend.models.session_state
import backend.models.user
import backend.models.user_card
import backend.models.user_card_deck
import backend.models.world_map
from backend.api.routes import (
    adventures,
    api_keys_api,
    audio_settings_api,
    auth_api,
    auth_settings_api,
    avatars,
    card_library_settings_api,
    cards_api,
    catalog_defaults_api,
    character_chats,
    config_api,
    data,
    decks_api,
    duels_api,
    leaderboard_api,
    library_settings_api,
    map_api,
    mcp_settings_api,
    model_discovery_api,
    narrator_voices_api,
    oauth_api,
    openrouter_api,
    setup_wizard_api,
    spa_index,
    stt_api,
    tts_api,
    tts_openai_compatible_api,
    tts_stream_api,
    tts_voices_api,
    user_characters,
    user_music,
    user_music_files,
    user_music_playlists,
    users_api,
    voice_map_api,
)
from backend.core.config import settings
from backend.core.database import get_db, run_db_migrations
from backend.mcp.server import mcp_router

# Configure logging based on .env settings
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(levelname)s:     %(name)s - %(message)s",
)

logger = logging.getLogger(__name__)


def _safe_join(base_dir: str, *parts: str) -> Optional[str]:
    """Safely join path parts and ensure result stays inside base_dir."""
    base_abs = os.path.abspath(base_dir)
    candidate = os.path.abspath(os.path.join(base_abs, *parts))
    try:
        if os.path.commonpath([candidate, base_abs]) != base_abs:
            return None
    except ValueError:
        return None
    return candidate


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Manages application startup and shutdown lifecycle."""
    # Database schema is managed exclusively by Alembic.
    await asyncio.to_thread(run_db_migrations)

    # Auto-import adventures
    from backend.api.routes.adventures.sessions import _cleanup_stale_empty_session_dirs
    from backend.core.database import AsyncSessionLocal
    from backend.engine.adventures.adventure_importer import AdventureTemplateImporter

    async with AsyncSessionLocal() as db:
        # Check if we have any admins in the database
        result = await db.execute(
            select(backend.models.user.User)
            .where(backend.models.user.User.role == "admin")
            .limit(1)
        )
        has_admin = result.scalars().first() is not None

        if not has_admin:
            logger.info("No admin user found. Please use the setup flow or create a root user.")

        # We no longer auto-import adventures here.
        # The client loads the default adventures from the online library after a user's first login.
        # Manual drops in DATA_DIR/imports/adventures are still processed for convenience.
        await AdventureTemplateImporter.import_from_directory(
            db,
            os.path.join(settings.DATA_DIR, "imports", "adventures"),
            delete_after=True,
        )

        # Best-effort cleanup for stale empty session directories at startup.
        session_ids_res = await db.execute(select(backend.models.game_session.GameSession.id))
        active_session_ids = {
            sid for sid in session_ids_res.scalars().all() if isinstance(sid, str)
        }
        removed_dirs = _cleanup_stale_empty_session_dirs(
            active_session_ids=active_session_ids,
            max_age_days=max(0, int(getattr(settings, "SESSION_EMPTY_DIR_CLEANUP_DAYS", 7))),
        )
        if removed_dirs:
            logger.info("Startup cleanup removed %s stale empty session directories.", removed_dirs)

    # Promoted music playlists: imported in the background.
    promoted_task = asyncio.create_task(_sync_promoted_music())

    yield

    promoted_task.cancel()


async def _sync_promoted_music() -> None:
    from backend.core.database import AsyncSessionLocal
    from backend.engine.music.promoted import sync_promoted_playlists

    try:
        async with AsyncSessionLocal() as db:
            count = await sync_promoted_playlists(db)
        logger.info("Promoted music playlists imported: %s", count)
    except IntegrityError:
        # Another server worker imported them at the same moment.
        logger.info("Promoted music playlists were imported by another worker.")
    except Exception:
        logger.exception("Importing the promoted music playlists failed.")


app = FastAPI(
    title="TaleWeaver",
    description="Backend API for the TaleWeaver text-adventure engine.",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    if isinstance(exc, HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=getattr(exc, "headers", None),
        )
    logger.exception(
        "Unhandled server error processing %s %s: %s", request.method, request.url.path, exc
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error occurred.", "error": str(exc)},
    )


# Security: Allowed hosts
# Configured via ALLOWED_HOSTS in .env (default: "*" = allow all).
# When running behind nginx (Docker), nginx is the security boundary.
# For a public non-proxied deployment, set ALLOWED_HOSTS=yourdomain.com
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts_list)

# Performance: Gzip compression
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Allow the Vue.js frontend (dev server) to reach the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        f"http://localhost:{settings.FRONTEND_PORT}",
        f"http://127.0.0.1:{settings.FRONTEND_PORT}",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "Accept",
        "X-Requested-With",
        "MCP-Protocol-Version",
        "Mcp-Method",
        "Mcp-Name",
        "Mcp-Session-Id",
    ],
)


# Security Headers Middleware
@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    # HSTS: enabled by default; nginx is expected to terminate TLS in production.
    # Disable in dev (when proxy_headers are not TLS-terminated) via
    # setting the ``Strict-Transport-Security`` response header to empty in
    # an upstream proxy, or by setting ``ENABLE_HSTS=false`` here.
    if getattr(settings, "ENABLE_HSTS", True):
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    # CSP keeps 'unsafe-inline' on style-src only (Vue/Vite dev requires it).
    # script-src remains strict ('self'); use nonces for any inline scripts.
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "img-src 'self' data: https:; "
        "script-src 'self' 'unsafe-eval' https://cdnjs.cloudflare.com https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdnjs.cloudflare.com https://cdn.jsdelivr.net; "
        "font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com; "
        "connect-src 'self' ws: wss: https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; "
        # Players' own music plays straight from https URLs (docs/specs/player_music.md).
        "media-src 'self' data: blob: https: http://localhost:* http://127.0.0.1:*; "
        "object-src 'none'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'"
    )
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(self), geolocation=(), payment=(), usb=()"
    )
    return response


app.include_router(narrator_voices_api.router, prefix="/api")
app.include_router(voice_map_api.router, prefix="/api")
app.include_router(audio_settings_api.router, prefix="/api")
app.include_router(config_api.router, prefix="/api")
app.include_router(catalog_defaults_api.router, prefix="/api")
app.include_router(setup_wizard_api.router, prefix="/api")
app.include_router(model_discovery_api.router, prefix="/api")
app.include_router(openrouter_api.router, prefix="/api")
app.include_router(adventures.router, prefix="/api")
app.include_router(avatars.router, prefix="/api")
app.include_router(user_characters.router, prefix="/api")
app.include_router(character_chats.router, prefix="/api")
app.include_router(user_music.router, prefix="/api")
app.include_router(cards_api.router, prefix="/api")
app.include_router(decks_api.router, prefix="/api")
app.include_router(duels_api.router, prefix="/api")
app.include_router(user_music_playlists.router, prefix="/api")
app.include_router(user_music_files.router, prefix="/api")
app.include_router(data.router, prefix="/api")
app.include_router(map_api.router, prefix="/api")
app.include_router(auth_api.router, prefix="/api")
app.include_router(users_api.router, prefix="/api")
app.include_router(leaderboard_api.router, prefix="/api")
app.include_router(api_keys_api.router, prefix="/api")
app.include_router(mcp_settings_api.router, prefix="/api")
app.include_router(library_settings_api.router, prefix="/api")
app.include_router(card_library_settings_api.router, prefix="/api")
app.include_router(auth_settings_api.router, prefix="/api")
app.include_router(tts_api.router, prefix="/api")
app.include_router(tts_stream_api.router, prefix="/api")
app.include_router(tts_voices_api.router, prefix="/api")
app.include_router(tts_openai_compatible_api.router, prefix="/api")
app.include_router(stt_api.router, prefix="/api")
app.include_router(oauth_api.router)
app.include_router(oauth_api.app_router, prefix="/api")
app.include_router(mcp_router)


# Ensure storage directories exist
os.makedirs(os.path.join(settings.DATA_DIR, "characters"), exist_ok=True)
os.makedirs(os.path.join(settings.DATA_DIR, "adventures"), exist_ok=True)
os.makedirs(os.path.join(settings.DATA_DIR, "adventures", "library"), exist_ok=True)
os.makedirs(os.path.join(settings.DATA_DIR, "adventures", "sessions"), exist_ok=True)
os.makedirs(os.path.join(settings.DATA_DIR, "logs"), exist_ok=True)
os.makedirs(os.path.join(settings.DATA_DIR, "users"), exist_ok=True)
os.makedirs(os.path.join(settings.DATA_DIR, "audio"), exist_ok=True)
os.makedirs(os.path.join(settings.DATA_DIR, "imports", "adventures"), exist_ok=True)
os.makedirs(os.path.join(settings.DATA_DIR, "presets", "adventures"), exist_ok=True)
os.makedirs("adventures", exist_ok=True)


class SafeStaticFiles(StaticFiles):
    """Custom StaticFiles that blocks access to sensitive files like the database
    and LLM debug logs.

    Blocked extensions:
      - Database files (.db, .db-shm, .db-wal)
      - LLM debug logs (.jsonl, .log)
      - Agent markdown notes and arbitrary text files (.md, .txt, .env)
    """

    _BLOCKED_EXTENSIONS = (
        ".db",
        ".db-shm",
        ".db-wal",
        ".jsonl",
        ".log",
        ".md",
        ".env",
        ".ini",
    )

    # Folders that belong to one player and are served by their own endpoints only
    # (uploaded music: signed links of GET /api/music/files/{track_id}; prepared speech streams:
    # GET /api/tts/stream/{token}), and the downloaded speech recognition models.
    _BLOCKED_PREFIXES = ("music_uploads/", "tts_streams/", "whisper_models/")

    @classmethod
    def _is_blocked(cls, lowered: str) -> bool:
        if any(lowered.endswith(ext) for ext in cls._BLOCKED_EXTENSIONS):
            return True
        normalized = os.path.normpath(lowered).replace("\\", "/").lstrip("/")
        return any(normalized.startswith(prefix) for prefix in cls._BLOCKED_PREFIXES)

    async def get_response(self, path: str, scope) -> Response:
        lowered = path.lower()
        if self._is_blocked(lowered):
            raise StarletteHTTPException(status_code=403, detail="Access denied")

        full_path, stat_result = self.lookup_path(path)
        if stat_result is None and "_thumb." in lowered:
            m = re.match(r"^(.*)_thumb(\.[a-zA-Z0-9]+)$", path, re.IGNORECASE)
            if m:
                source_rel = f"{m.group(1)}{m.group(2)}"
                source_full, source_stat = self.lookup_path(source_rel)
                if source_stat is not None and os.path.isfile(source_full):
                    try:
                        from backend.engine.media.media_engine import MediaEngine

                        await MediaEngine._generate_thumbnail(source_full)
                    except Exception as e:
                        logger.warning(
                            "Dynamic thumbnail generation failed for %s: %s", source_full, e
                        )

        resp = await super().get_response(path, scope)
        if resp.status_code == 200:
            check_path = (
                full_path
                if (full_path and os.path.isfile(full_path))
                else self.lookup_path(path)[0]
            )
            if check_path and os.path.isfile(check_path):
                try:
                    with open(check_path, "rb") as f:
                        if b"<svg" in f.read(512).lower():
                            resp.headers["Content-Type"] = "image/svg+xml"
                except OSError:
                    pass
        return resp


# Mount the entire DATA_DIR under /data for robustness, with security filters
app.mount("/data", SafeStaticFiles(directory=os.path.abspath(settings.DATA_DIR)), name="data")

# Shipped default Talewyrd Core card & starter deck artwork
from backend.engine.cards.default_art import DEFAULT_ART_DIR, DEFAULT_ART_URL_PREFIX  # noqa: E402

if DEFAULT_ART_DIR.is_dir():
    app.mount(
        DEFAULT_ART_URL_PREFIX,
        StaticFiles(directory=str(DEFAULT_ART_DIR)),
        name="card_art",
    )

# Resolve static directories relative to this file so the app works regardless of CWD
BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
BACKEND_ASSETS_DIR = BACKEND_DIR / "static" / "assets"
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend_dist"
BACKEND_ASSETS_DIR.mkdir(parents=True, exist_ok=True)


# Defined before the SPA catch-all below: Starlette matches routes in order, so a
# later definition would be shadowed by ``/{catchall:path}`` and answer index.html.
@app.get("/health", tags=["Health"])
@app.get("/api/health", tags=["Health"])
async def health_check() -> dict:
    """Liveness signal for load balancers and the frontend's backend status banner.

    Under ``/api`` too, so the frontend reaches it through the same proxy as every API call.
    No auth and no database access: it must answer fast while the rest of the app is busy.
    """
    return {"status": "ok"}


@app.post("/api/ping")
async def ping():
    return {"message": "pong"}


# Serve frontend if available (Production/Docker mode)
if FRONTEND_DIST_DIR.is_dir():
    # First, define a route for assets that checks both backend and frontend folders
    @app.get("/assets/{path:path}")
    async def serve_assets(path: str):
        # 1. Try backend static assets (like catalog images)
        backend_asset = _safe_join(str(BACKEND_ASSETS_DIR), path)
        if backend_asset and os.path.isfile(backend_asset):
            return FileResponse(backend_asset)

        # 2. Try frontend built assets (JS, CSS)
        frontend_asset = _safe_join(str(FRONTEND_DIST_DIR / "assets"), path)
        if frontend_asset and os.path.isfile(frontend_asset):
            return FileResponse(frontend_asset)

        return {"error": "Asset not found"}

    # Catch-all for SPA client-side routing
    @app.get("/{catchall:path}")
    async def serve_spa(catchall: str, db: AsyncSession = Depends(get_db)):
        # Unknown API or MCP endpoints must fail cleanly, never as the SPA's index.html
        if catchall == "api" or catchall.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        if catchall == "mcp" or catchall.startswith("mcp/"):
            raise HTTPException(status_code=404, detail="MCP endpoint not found")

        # Check if the specific file exists in frontend_dist (e.g. favicon.ico)
        full_path = _safe_join(str(FRONTEND_DIST_DIR), catchall)
        if catchall and catchall != "index.html" and full_path and os.path.isfile(full_path):
            return FileResponse(full_path)

        # Otherwise serve the index.html for the SPA, its image CSP extended by the
        # adventure library sources.
        return await spa_index.index_response(db, FRONTEND_DIST_DIR / "index.html")
else:
    # Standard mount for development
    app.mount("/assets", StaticFiles(directory=BACKEND_ASSETS_DIR), name="assets")

    @app.get("/", tags=["Development"])
    async def dev_root() -> dict:
        return {
            "name": "TaleWeaver Backend API",
            "status": "online",
            "docs": "/docs",
            "frontend_dev_url": "http://localhost:5173",
            "message": "Backend is running. In development mode, start and open the frontend on http://localhost:5173 ('cd frontend; npm run dev') or run 'npm run build' in /frontend to serve the web UI directly on port 8000.",
        }


def start(*, reload: bool | None = None) -> None:
    """Start the TaleWeaver backend server."""
    import uvicorn

    # On Windows, reload mode spawns a watchdog process and can produce noisy
    # KeyboardInterrupt traces on shutdown. Keep reload opt-in for local dev.
    if reload is None:
        reload = os.getenv("TALEWEAVER_RELOAD", "0").lower() in {"1", "true", "yes", "on"}
    uvicorn.run(
        "backend.main:app",
        host=settings.BACKEND_HOST,
        port=settings.BACKEND_PORT,
        reload=reload,
    )


def dev() -> None:
    """Start the TaleWeaver backend server with auto-reload enabled."""
    start(reload=True)


if __name__ == "__main__":
    start()
