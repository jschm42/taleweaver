"""The default adventure comes from the online library and reaches every new user once."""

import json
from collections.abc import Callable

import pytest
from sqlalchemy import func, select

from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.services import default_adventures
from backend.services.adventure_library import installer
from backend.services.adventure_library.catalog import LibraryError, LibraryService
from backend.services.adventure_library.models import AdventureLibrary, LibraryEntry
from tests.conftest import TestSessionLocal
from tests.server_settings_helpers import seed_server_settings

pytestmark = pytest.mark.asyncio

IMPORT = "/api/adventures/import-defaults"
REIMPORT = "/api/adventures/reimport-defaults"
CHECK = "/api/adventures/check-defaults"
ARCHITECT = default_adventures.DEFAULT_ADVENTURES[0]


def _manifest() -> bytes:
    manifest = {
        "format": "TaleWeaver",
        "version": "1.6.0",
        "adventure": {
            "origin_id": ARCHITECT.origin_id,
            "title": ARCHITECT.title,
            "teaser": "From the library",
            "version": "3.0.2",
            "age_rating": 0,
            "content_warnings": [],
            "start_scene_id": "HUB",
        },
        "protagonist": {"name": "The Catalyst", "role": "Weaver"},
        "start_scene_id": "HUB",
        "scenes": [{"id": "HUB", "label": "Hub", "description": "A quiet hall."}],
        "exits": [],
        "npcs": [],
        "objects": [],
    }
    return json.dumps(manifest).encode("utf-8")


@pytest.fixture
def library(monkeypatch, tmp_path) -> Callable[..., list[str]]:
    """Serve a library without the network; returns the list of downloaded slugs."""
    monkeypatch.setattr(installer, "bundle_path", lambda slug: tmp_path / f"{slug}.adz")

    def serve(*, listed: bool = True, error: LibraryError | None = None) -> list[str]:
        downloads: list[str] = []
        entry = LibraryEntry(
            id=ARCHITECT.origin_id,
            slug="the-architect",
            title=ARCHITECT.title,
            version="3.0.2",
            age_rating=0,
            files=["adventure.adv"],
        )

        async def get_library(self, *, force_refresh: bool = False) -> AdventureLibrary:
            if error is not None:
                raise error
            return AdventureLibrary(schema=1, adventures=[entry] if listed else [])

        async def fetch_files(item, http_client=None, service=None) -> dict[str, bytes]:
            downloads.append(item.slug)
            return {"adventure.adv": _manifest()}

        monkeypatch.setattr(LibraryService, "get_library", get_library)
        monkeypatch.setattr(installer, "fetch_files", fetch_files)
        return downloads

    return serve


async def _teasers() -> list[str]:
    async with TestSessionLocal() as session:
        query = select(AdventureTemplate.teaser).where(AdventureTemplate.title == ARCHITECT.title)
        return list((await session.execute(query)).scalars())


async def _user() -> User:
    async with TestSessionLocal() as session:
        return (await session.execute(select(User).where(User.username == "test_user"))).scalar()


async def test_sign_in_does_not_wait_for_the_library(auth_client, library):
    # Arrange
    downloads = library()

    # Act
    response = await auth_client.get("/api/auth/me")

    # Assert
    assert response.status_code == 200
    assert response.json()["has_imported_defaults"] is False
    assert downloads == []


async def test_defaults_are_installed_once(auth_client, library):
    # Arrange
    downloads = library()

    # Act
    first = await auth_client.post(IMPORT)
    second = await auth_client.post(IMPORT)

    # Assert
    assert (first.json()["status"], second.json()["status"]) == ("success", "skipped")
    assert downloads == ["the-architect"]
    assert await _teasers() == ["From the library"]
    assert (await _user()).has_imported_defaults is True


@pytest.mark.parametrize("problem", ["offline", "not listed", "source off"])
async def test_failure_is_retried_on_the_next_visit(auth_client, db_session, library, problem):
    # Arrange
    library(
        listed=problem != "not listed",
        error=LibraryError("no connection") if problem == "offline" else None,
    )
    if problem == "source off":
        await seed_server_settings(db_session, library_settings={"builtin_enabled": False})
        await db_session.commit()

    # Act
    failed = await auth_client.post(IMPORT)
    flag_after_failure = (await _user()).has_imported_defaults
    if problem == "source off":
        await seed_server_settings(db_session, library_settings={"builtin_enabled": True})
        await db_session.commit()
    library()
    retried = await auth_client.post(IMPORT)

    # Assert
    assert (failed.status_code, failed.json()["status"]) == (200, "unavailable")
    assert flag_after_failure is False
    assert retried.json()["status"] == "success"
    assert len(await _teasers()) == 1


async def test_only_a_restore_replaces_an_existing_copy(auth_client, db_session, library):
    # Arrange
    downloads = library()
    db_session.add(
        AdventureTemplate(
            title=ARCHITECT.title,
            teaser="My version",
            owner_id=(await _user()).id,
            origin_id=ARCHITECT.origin_id,
        )
    )
    await db_session.commit()

    # Act
    first_visit = await auth_client.post(IMPORT)
    kept = await _teasers()
    check = await auth_client.get(CHECK)
    restored = await auth_client.post(REIMPORT)

    # Assert
    assert first_visit.status_code == 200
    assert kept == ["My version"]
    assert check.json()["available_imports"][0]["already_exists"] is True
    assert restored.status_code == 200
    assert await _teasers() == ["From the library"]
    assert downloads == ["the-architect"]


async def test_claim_is_atomic(auth_client):
    # Arrange
    user_id = (await _user()).id

    # Act
    async with TestSessionLocal() as first, TestSessionLocal() as second:
        won_first = await default_adventures._set_flag(first, user_id, True)
        won_second = await default_adventures._set_flag(second, user_id, True)

    # Assert
    assert (won_first, won_second) == (True, False)
    async with TestSessionLocal() as session:
        count = await session.scalar(select(func.count()).select_from(AdventureTemplate))
    assert count == 0
