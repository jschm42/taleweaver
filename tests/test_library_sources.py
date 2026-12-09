"""Unit tests for adventure library sources: URL rules, source lists, SSRF guard, caches."""

import json
import socket

import httpx
import pytest

from backend.core.config import settings
from backend.core.tts_preferences import USER_SCOPED_GAME_SETTING_KEYS
from backend.services.adventure_library import catalog as catalog_module
from backend.services.adventure_library import url_guard
from backend.services.adventure_library.catalog import LibraryError, LibraryService
from backend.services.adventure_library.sources import (
    USER_SOURCES_KEY,
    LibrarySettings,
    LibrarySource,
    SourceUrlError,
    StoredSource,
    available_sources,
    default_source_id,
    normalize_source_url,
)
from backend.services.adventure_library.url_guard import BlockedHostError, PublicOnlyTransport

BASE = "https://raw.githubusercontent.com/jschm42/taleweaver-adventures/main"
MIRROR = "https://mirror.example.org/library"


@pytest.fixture(autouse=True)
def isolated_library(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "ADVENTURE_LIBRARY_URL", BASE)
    catalog_module._CACHES.clear()
    yield
    catalog_module._CACHES.clear()


def _index(name: str, slug: str) -> dict:
    return {
        "schema": 1,
        "name": name,
        "adventures": [
            {
                "id": f"origin-{slug}",
                "slug": slug,
                "title": slug.title(),
                "version": "1.0.0",
                "format_version": "1.6.0",
                "files": ["adventure.adv"],
            }
        ],
    }


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://example.org/lib/", "https://example.org/lib"),
        ("https://Example.org:8443/a/b?x=1#y", "https://example.org:8443/a/b"),
        (
            "https://github.com/someone/my-adventures",
            "https://raw.githubusercontent.com/someone/my-adventures/main",
        ),
        (
            "https://github.com/someone/my-adventures.git",
            "https://raw.githubusercontent.com/someone/my-adventures/main",
        ),
        (
            "https://github.com/someone/repo/tree/dev/library",
            "https://raw.githubusercontent.com/someone/repo/dev/library",
        ),
    ],
)
def test_normalize_source_url(raw, expected):
    # Act / Assert
    assert normalize_source_url(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "http://example.org/lib",
        "ftp://example.org/lib",
        "https://user:secret@example.org/lib",
        "https://localhost/lib",
        "https://127.0.0.1/lib",
        "https://10.0.0.5/lib",
        "https://[::1]/lib",
        "https://nas.local/lib",
        "https://example.org/a/../b",
    ],
)
def test_normalize_source_url_rejects_unsafe_player_urls(raw):
    # Act / Assert
    with pytest.raises(SourceUrlError):
        normalize_source_url(raw)


def test_admin_sources_may_point_to_internal_hosts():
    # Act
    url = normalize_source_url("https://10.0.0.5/lib", allow_local=True)

    # Assert
    assert url == "https://10.0.0.5/lib"


def test_library_sources_are_a_player_owned_setting():
    # Assert: personal_game_settings keeps the key, ServerSettings never stores it.
    assert USER_SOURCES_KEY in USER_SCOPED_GAME_SETTING_KEYS


def test_available_sources_orders_builtin_server_then_own():
    # Arrange
    config = LibrarySettings(sources=[StoredSource(id="lan", name="LAN", url=MIRROR)])
    personal = {USER_SOURCES_KEY: [{"id": "mine", "name": "Mine", "url": MIRROR}]}

    # Act
    sources = available_sources(config, personal)

    # Assert
    assert [(s.id, s.kind) for s in sources] == [
        ("official", "builtin"),
        ("server:lan", "server"),
        ("user:mine", "user"),
    ]
    assert [s.trusted for s in sources] == [True, True, False]


def test_admin_can_hide_builtin_and_forbid_player_sources():
    # Arrange
    config = LibrarySettings(
        builtin_enabled=False,
        allow_user_sources=False,
        default_source_id="official",
        sources=[StoredSource(id="lan", name="LAN", url=MIRROR)],
    )
    personal = {USER_SOURCES_KEY: [{"id": "mine", "name": "Mine", "url": MIRROR}]}

    # Act
    sources = available_sources(config, personal)

    # Assert: the hidden default falls back to the first shared source.
    assert [s.id for s in sources] == ["server:lan"]
    assert default_source_id(config, sources) == "server:lan"


def test_broken_player_sources_are_skipped():
    # Arrange
    personal = {USER_SOURCES_KEY: [{"id": "BAD ID", "name": "x", "url": MIRROR}, "junk"]}

    # Act
    sources = available_sources(LibrarySettings(), personal)

    # Assert
    assert [s.id for s in sources] == ["official"]


@pytest.mark.parametrize("host", ["127.0.0.1", "10.1.2.3", "169.254.169.254", "::1", "100.64.0.1"])
async def test_guard_refuses_literal_non_public_addresses(host):
    # Act / Assert
    with pytest.raises(OSError):
        await url_guard.public_addresses(host, 443)


async def test_guard_refuses_names_that_resolve_inward(monkeypatch):
    # Arrange
    async def fake_getaddrinfo(host, port, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.10", port))]

    loop = __import__("asyncio").get_running_loop()
    monkeypatch.setattr(loop, "getaddrinfo", fake_getaddrinfo)
    transport = PublicOnlyTransport()

    # Act / Assert
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(BlockedHostError):
            await client.get("https://rebind.example.org/library.json")


async def test_guard_lets_public_addresses_through():
    # Act
    addresses = await url_guard.public_addresses("93.184.216.34", 443)

    # Assert
    assert addresses == ["93.184.216.34"]


async def test_each_source_has_its_own_cache_and_disk_copy():
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.github.com":
            return httpx.Response(403)
        if request.url.host == "mirror.example.org":
            return httpx.Response(200, json=_index("Mirror", "mirror-quest"))
        return httpx.Response(200, json=_index("Official", "official-quest"))

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    mirror = LibrarySource(id="user:m", name="Mirror", url=MIRROR, kind="user")

    # Act
    official_library = await LibraryService(client).get_library()
    mirror_service = LibraryService(client, mirror)
    mirror_library = await mirror_service.get_library()

    # Assert
    assert [e.slug for e in official_library.adventures] == ["official-quest"]
    assert [e.slug for e in mirror_library.adventures] == ["mirror-quest"]
    assert mirror_library.name == "Mirror"
    assert mirror_service.url("mirror-quest", "adventure.adv") == (
        f"{MIRROR}/mirror-quest/adventure.adv"
    )
    official_copy = json.loads(catalog_module.cache_path().read_text(encoding="utf-8"))
    mirror_copy = json.loads(catalog_module.cache_path(MIRROR).read_text(encoding="utf-8"))
    assert official_copy["name"] == "Official"
    assert mirror_copy["name"] == "Mirror"


async def test_oversized_index_is_rejected():
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b" " * (catalog_module.MAX_INDEX_BYTES + 1))

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    source = LibrarySource(id="user:big", name="Big", url=MIRROR, kind="user")

    # Act / Assert
    with pytest.raises(LibraryError, match="exceeds"):
        await LibraryService(client, source).get_library()
