"""API tests for library sources: admin settings, source-aware catalogs and the image CSP."""

import pytest
from sqlalchemy import select

from backend.api.routes import spa_index
from backend.api.routes.adventures import library as library_routes
from backend.core.auth import create_access_token, get_password_hash
from backend.core.config import settings
from backend.models.user import User
from backend.services.adventure_library.catalog import LibraryService
from backend.services.adventure_library.models import AdventureLibrary, LibraryEntry
from backend.services.adventure_library.sources import LibrarySource

SOURCES = "/api/adventures/library/sources"
ORIGINS = "/api/adventures/library/image-origins"
CATALOG = "/api/adventures/library/catalog"
ADMIN = "/api/settings/library"
BASE = "https://raw.githubusercontent.com/jschm42/taleweaver-adventures/main"
CLUB = {"id": "club", "name": "Club", "url": "https://club.example.org/lib"}


class SourceStub(LibraryService):
    """Serves one entry named after the source, so a test sees which source answered."""

    def __init__(self, source: LibrarySource) -> None:
        super().__init__(source=source)

    async def get_library(self, *, force_refresh: bool = False) -> AdventureLibrary:
        slug = self.source.id.replace(":", "-")
        entry = LibraryEntry(
            id=f"origin-{slug}",
            slug=slug,
            title=slug,
            version="1.0.0",
            age_rating=12,
            cover="assets/cover.jpg",
            files=["adventure.adv", "assets/cover.jpg"],
        )
        return AdventureLibrary(schema=1, name=self.source.name, adventures=[entry])

    def is_stale(self) -> bool:
        return False


@pytest.fixture(autouse=True)
def stub_sources(monkeypatch):
    monkeypatch.setattr(settings, "ADVENTURE_LIBRARY_URL", BASE)
    monkeypatch.setattr(library_routes, "_make_service", SourceStub)


async def _save_admin(client, **overrides):
    payload = {"builtin_enabled": True, "default_source_id": "official", "sources": [CLUB]}
    payload.update(overrides)
    return await client.put(ADMIN, json=payload)


async def test_sources_default_to_the_builtin_source(auth_client):
    # Act
    response = await auth_client.get(SOURCES)

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert body["default_source_id"] == "official"
    assert [(s["id"], s["kind"]) for s in body["sources"]] == [("official", "builtin")]


async def test_player_browses_an_admin_source(auth_client):
    # Arrange
    await _save_admin(auth_client)

    # Act
    listed = await auth_client.get(SOURCES)
    catalog = await auth_client.get(CATALOG, params={"source": "server:club"})

    # Assert
    assert [s["id"] for s in listed.json()["sources"]] == ["official", "server:club"]
    assert catalog.status_code == 200
    body = catalog.json()
    assert body["source_id"] == "server:club"
    assert body["library_name"] == "Club"
    assert body["items"][0]["cover_url"] == (
        "https://club.example.org/lib/server-club/assets/cover.jpg"
    )


async def test_unknown_source_is_not_found(auth_client):
    # Act
    response = await auth_client.get(CATALOG, params={"source": "user:nobody"})

    # Assert
    assert response.status_code == 404


async def test_install_uses_the_named_source(auth_client, monkeypatch):
    # Arrange
    await _save_admin(auth_client)
    calls: list[str] = []

    async def fake_install(db, entry, *, owner_id, service=None):
        calls.append(service.source.id)
        return "template-x"

    monkeypatch.setattr(library_routes, "install_entry", fake_install)

    # Act
    response = await auth_client.post(
        "/api/adventures/library/install",
        json={"id": "origin-server-club", "source": "server:club"},
    )

    # Assert
    assert response.status_code == 200, response.text
    assert calls == ["server:club"]


async def test_admin_hides_builtin_and_sets_the_default(auth_client):
    # Act
    saved = await _save_admin(
        auth_client,
        builtin_enabled=False,
        default_source_id="server:lan",
        sources=[{"id": "lan", "name": "LAN", "url": "https://10.0.0.9/lib"}],
    )
    listed = await auth_client.get(SOURCES)
    catalog = await auth_client.get(CATALOG)

    # Assert
    assert saved.status_code == 200, saved.text
    assert saved.json()["builtin"]["url"] == BASE
    assert [s["id"] for s in listed.json()["sources"]] == ["server:lan"]
    assert listed.json()["default_source_id"] == "server:lan"
    assert catalog.json()["source_id"] == "server:lan"


async def test_admin_default_must_be_a_configured_source(auth_client):
    # Act
    response = await _save_admin(auth_client, default_source_id="server:missing")

    # Assert
    assert response.status_code == 422


async def test_admin_source_must_use_https(auth_client):
    # Act
    response = await _save_admin(
        auth_client, sources=[{"name": "Plain", "url": "http://plain.example.org"}]
    )

    # Assert
    assert response.status_code == 422


async def test_library_settings_are_admin_only(client, db_session):
    # Arrange
    db_session.add(User(username="player", hashed_password=get_password_hash("pw"), role="user"))
    await db_session.commit()
    assert await db_session.scalar(select(User.id).where(User.username == "player"))
    token = create_access_token({"sub": "player"})

    # Act
    response = await client.put(
        ADMIN, json={"sources": []}, headers={"Authorization": f"Bearer {token}"}
    )

    # Assert
    assert response.status_code == 403


async def test_image_origins_name_every_source_without_sign_in(auth_client):
    # Arrange
    await _save_admin(auth_client)
    auth_client.headers.pop("Authorization", None)

    # Act
    response = await auth_client.get(ORIGINS)

    # Assert
    assert response.status_code == 200
    assert response.json() == {
        "origins": ["https://raw.githubusercontent.com", "https://club.example.org"]
    }


async def test_served_index_allows_the_source_origins(auth_client, db_session, tmp_path):
    # Arrange
    await _save_admin(auth_client)
    index = tmp_path / "index.html"
    index.write_text(
        "<meta http-equiv=\"Content-Security-Policy\" content=\"img-src 'self'; font-src 'self'\">",
        encoding="utf-8",
    )

    # Act
    response = await spa_index.index_response(db_session, index)

    # Assert
    assert response.headers["cache-control"] == "no-cache"
    assert (
        b"img-src 'self' https://raw.githubusercontent.com https://club.example.org;"
        in response.body
    )
