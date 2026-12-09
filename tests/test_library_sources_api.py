"""API tests for library sources: player sources, admin settings and source-aware catalogs."""

from typing import Any

import pytest
from sqlalchemy import select

from backend.api.routes.adventures import library as library_routes
from backend.core.auth import create_access_token, get_password_hash
from backend.core.config import settings
from backend.models.user import User
from backend.services.adventure_library.catalog import LibraryService
from backend.services.adventure_library.models import AdventureLibrary, LibraryEntry
from backend.services.adventure_library.sources import LibrarySource

SOURCES = "/api/adventures/library/sources"
CATALOG = "/api/adventures/library/catalog"
ADMIN = "/api/settings/library"
BASE = "https://raw.githubusercontent.com/jschm42/taleweaver-adventures/main"


class SourceStub(LibraryService):
    """Serves one entry named after the source, so a test sees which source answered."""

    cover_type = "image/jpeg"

    def __init__(self, source: LibrarySource) -> None:
        super().__init__(source=source)

    async def fetch_asset(self, *parts: str, limit: int) -> tuple[bytes, str]:
        return b"cover-bytes", self.cover_type

    async def get_library(self, *, force_refresh: bool = False) -> AdventureLibrary:
        slug = self.source.id.replace(":", "-")
        entry = LibraryEntry(
            id=f"origin-{slug}",
            slug=slug,
            title=slug,
            version="1.0.0",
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


async def _put_own(client, *sources: dict[str, Any]):
    return await client.put(SOURCES, json={"sources": list(sources)})


async def test_sources_default_to_the_builtin_source(auth_client):
    # Act
    response = await auth_client.get(SOURCES)

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert body["default_source_id"] == "official"
    assert body["allow_user_sources"] is True
    assert [(s["id"], s["kind"], s["editable"]) for s in body["sources"]] == [
        ("official", "builtin", False)
    ]


async def test_player_adds_a_source_and_browses_it(auth_client):
    # Act
    saved = await _put_own(
        auth_client, {"id": "friends", "name": "Friends", "url": "https://github.com/f/advs"}
    )
    catalog = await auth_client.get(CATALOG, params={"source": "user:friends"})

    # Assert
    assert saved.status_code == 200, saved.text
    own = saved.json()["sources"][-1]
    assert own == {
        "id": "user:friends",
        "name": "Friends",
        "url": "https://raw.githubusercontent.com/f/advs/main",
        "kind": "user",
        "editable": True,
    }
    assert catalog.status_code == 200
    assert catalog.json()["source_id"] == "user:friends"
    assert catalog.json()["library_name"] == "Friends"
    assert [i["entry"]["slug"] for i in catalog.json()["items"]] == ["user-friends"]


async def test_player_source_must_not_point_to_the_local_network(auth_client):
    # Act
    response = await _put_own(auth_client, {"name": "LAN", "url": "https://192.168.0.2/lib"})

    # Assert
    assert response.status_code == 422


async def test_unknown_source_is_not_found(auth_client):
    # Act
    response = await auth_client.get(CATALOG, params={"source": "user:nobody"})

    # Assert
    assert response.status_code == 404


async def test_install_uses_the_named_source(auth_client, monkeypatch):
    # Arrange
    await _put_own(auth_client, {"id": "friends", "name": "Friends", "url": "https://f.example"})
    calls: list[str] = []

    async def fake_install(db, entry, *, owner_id, service=None):
        calls.append(service.source.id)
        return "template-x"

    monkeypatch.setattr(library_routes, "install_entry", fake_install)

    # Act
    response = await auth_client.post(
        "/api/adventures/library/install",
        json={"id": "origin-user-friends", "source": "user:friends"},
    )

    # Assert
    assert response.status_code == 200, response.text
    assert calls == ["user:friends"]


async def test_admin_sources_default_and_switch_off_player_sources(auth_client):
    # Arrange
    await _put_own(auth_client, {"id": "mine", "name": "Mine", "url": "https://m.example"})

    # Act
    saved = await auth_client.put(
        ADMIN,
        json={
            "builtin_enabled": False,
            "default_source_id": "server:club",
            "allow_user_sources": False,
            "sources": [{"id": "club", "name": "Club", "url": "https://10.0.0.9/lib"}],
        },
    )
    listed = await auth_client.get(SOURCES)
    refused = await _put_own(auth_client, {"name": "Again", "url": "https://a.example"})
    catalog = await auth_client.get(CATALOG)

    # Assert
    assert saved.status_code == 200, saved.text
    assert saved.json()["builtin"]["url"] == BASE
    assert [s["id"] for s in listed.json()["sources"]] == ["server:club"]
    assert listed.json()["default_source_id"] == "server:club"
    assert refused.status_code == 403
    assert catalog.json()["source_id"] == "server:club"


async def test_admin_default_must_be_a_shared_source(auth_client):
    # Act
    response = await auth_client.put(ADMIN, json={"default_source_id": "user:mine", "sources": []})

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


async def test_covers_outside_the_csp_are_served_by_the_server(auth_client):
    # Arrange
    await _put_own(auth_client, {"id": "friends", "name": "Friends", "url": "https://f.example"})

    # Act
    official = await auth_client.get(CATALOG)
    friends = await auth_client.get(CATALOG, params={"source": "user:friends"})
    cover_url = friends.json()["items"][0]["cover_url"]
    cover = await auth_client.get(cover_url)

    # Assert
    assert official.json()["items"][0]["cover_url"].startswith(BASE)
    assert cover_url == (
        "/api/adventures/library/cover?source=user%3Afriends&id=origin-user-friends"
    )
    assert cover.status_code == 200
    assert cover.headers["content-type"] == "image/jpeg"
    assert cover.content == b"cover-bytes"


async def test_cover_proxy_refuses_non_raster_images(auth_client, monkeypatch):
    # Arrange
    await _put_own(auth_client, {"id": "friends", "name": "Friends", "url": "https://f.example"})
    monkeypatch.setattr(SourceStub, "cover_type", "image/svg+xml")

    # Act
    response = await auth_client.get(
        "/api/adventures/library/cover",
        params={"source": "user:friends", "id": "origin-user-friends"},
    )

    # Assert
    assert response.status_code == 502
