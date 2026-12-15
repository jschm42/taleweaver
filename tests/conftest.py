"""
Shared pytest fixtures for TaleWeaver backend tests.

Uses an in-memory SQLite database so tests are fully isolated and
never touch the production database. All LLM calls are mocked to
avoid API costs and network latency.
"""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# ---------------------------------------------------------------------------
# In-memory test database
# ---------------------------------------------------------------------------
from sqlalchemy.pool import StaticPool

import backend.core.database as core_database
from backend.core.auth import create_access_token, get_password_hash
from backend.core.database import get_db
from backend.main import app
from backend.models.base import Base
from backend.models.user import User
from tests.server_settings_helpers import seed_server_settings

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    echo=False,
    poolclass=StaticPool,
)
TestSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def override_get_db():
    """FastAPI dependency override that yields a test DB session."""
    async with TestSessionLocal() as session:
        yield session


@pytest_asyncio.fixture(scope="function", autouse=True)
async def setup_test_db():
    """Creates all tables before each test and drops them afterwards."""
    original_session_local = core_database.AsyncSessionLocal
    core_database.AsyncSessionLocal = TestSessionLocal
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    core_database.AsyncSessionLocal = original_session_local


@pytest.fixture(autouse=True)
def isolated_generation_error_log(monkeypatch, tmp_path):
    """Keeps generation error log entries written by tests out of the real data dir."""
    from backend.core import generation_error_log

    monkeypatch.setattr(generation_error_log, "_log_dir", lambda: str(tmp_path / "logs"))
    monkeypatch.setattr(generation_error_log, "_state", {})
    return tmp_path / "logs" / generation_error_log.LOG_FILE_NAME


@pytest.fixture(autouse=True)
def stub_world_generator(monkeypatch):
    """Global stub for WorldGenerator.generate_world.

    Prevents live Ollama/LLM calls for every test that triggers background
    adventure generation.  The stub creates a minimal START scene and marks
    the template as ready so that all downstream assertions (is_ready, status,
    scene existence) still pass.

    Individual tests that need different generation behaviour should call
    ``monkeypatch.setattr`` *inside* the test body – monkeypatch patches
    applied within a test override this fixture's patch.
    """
    from backend.models.adventure_template import AdventureTemplate
    from backend.models.world_entity import WorldScene

    async def _fake_generate_world(
        db, user=None, template_id=None, adventure_id=None, *args, **kwargs
    ):
        adv_id = template_id or adventure_id
        if not adv_id:
            return

        # Create a minimal START scene so session-start logic has a scene to clone.
        existing = await db.get(WorldScene, "START")
        if not existing:
            db.add(
                WorldScene(
                    id="START",
                    template_id=adv_id,
                    label="Starting Room",
                    description="A minimal scene created by the test stub.",
                    image_url=None,
                )
            )

        # Mark template as ready.
        adv = await db.get(AdventureTemplate, adv_id)
        if adv:
            adv.is_ready = True
            adv.creation_status = "Ready"

        await db.commit()

    monkeypatch.setattr(
        "backend.api.routes.adventures.adventure_creation.WorldGenerator.generate_world",
        _fake_generate_world,
    )


@pytest_asyncio.fixture
async def client():
    """
    Provides an AsyncClient wired to the FastAPI app with the test DB
    and the heartbeat daemon disabled (lifespan is skipped via transport).
    """
    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def auth_client(client: AsyncClient) -> AsyncClient:
    """Provides an authenticated client bound to a seeded test user."""
    username = "test_user"

    async with TestSessionLocal() as session:
        user = User(
            username=username,
            hashed_password=get_password_hash("test_password"),
            role="admin",
        )
        await seed_server_settings(
            session,
            llm_settings={
                "small_model": "llama3.2",
                "small_model_provider": "ollama",
                "complex_model": "qwen2.5",
                "complex_model_provider": "ollama",
                "generator_model": "qwen2.5",
                "generator_model_provider": "ollama",
                "preferred_provider": "ollama",
                "ollama_url": "http://localhost:11434",
            },
            t2i_settings={
                "simple_model": "sdxl",
                "simple_model_provider": "local",
                "advanced_model": "sdxl",
                "advanced_model_provider": "local",
            },
        )
        session.add(user)
        await session.commit()

    token = create_access_token({"sub": username})
    client.headers.update({"Authorization": f"Bearer {token}"})
    yield client


@pytest_asyncio.fixture
async def db_session() -> AsyncSession:
    """Yields a database session from the test engine."""
    async with TestSessionLocal() as session:
        yield session


@pytest_asyncio.fixture(autouse=True)
def _patch_external_generation_and_media(monkeypatch, request):
    """Autouse fixture to stub external LLM/world generation and media generation.

    Many tests assume generation happens in background; to keep tests deterministic
    when no local Ollama or image backend is running we stub the heavy calls.
    Individual tests may still monkeypatch these targets for custom behavior.
    """

    # MediaEngine unit tests should exercise the real wrappers and decide their own patches.
    if request.node.fspath.basename == "test_media_engine.py":
        yield
        return

    async def _fake_generate_world(*args, **kwargs):
        return None

    async def _fake_generate_entity_image(*args, **kwargs):
        return "/data/adventures/test/protagonist.png"

    async def _fake_generate_scene_image(*args, **kwargs):
        return "/data/adventures/test/scene.png"

    async def _fake_generate_adventure_cover(*args, **kwargs):
        return "/data/adventures/test/cover.png"

    # Patch both the engine class and the reference used by the templates/routes module.
    monkeypatch.setattr(
        "backend.engine.world.world_generator.WorldGenerator.generate_world",
        _fake_generate_world,
        raising=False,
    )
    monkeypatch.setattr(
        "backend.api.routes.adventures.adventure_creation.WorldGenerator.generate_world",
        _fake_generate_world,
        raising=False,
    )
    # The post-generation validate/auto-fix pass would otherwise call real LLM providers.
    monkeypatch.setattr(
        "backend.api.routes.adventures.editing.auto_fix.run_auto_fix_pass_safely",
        _fake_generate_world,
        raising=False,
    )

    # Generation and imports condense the story text into a GM summary with the small model.
    async def _no_gm_summary(*args, **kwargs):
        return ""

    monkeypatch.setattr(
        "backend.engine.adventures.gm_summary.generate_gm_summary",
        _no_gm_summary,
        raising=False,
    )

    monkeypatch.setattr(
        "backend.engine.media.media_engine.MediaEngine.generate_entity_image",
        _fake_generate_entity_image,
        raising=False,
    )
    monkeypatch.setattr(
        "backend.engine.media.media_engine.MediaEngine.generate_scene_image",
        _fake_generate_scene_image,
        raising=False,
    )
    monkeypatch.setattr(
        "backend.engine.media.media_engine.MediaEngine.generate_adventure_cover",
        _fake_generate_adventure_cover,
        raising=False,
    )

    yield
