"""Unit tests for adventure library sources: URL rules, source lists, CSP origins, caches."""

import json

import httpx
import pytest

from backend.core.config import settings
from backend.services.adventure_library import catalog as catalog_module
from backend.services.adventure_library.catalog import LibraryError, LibraryService
from backend.services.adventure_library.index_csp import image_origins, with_image_origins
from backend.services.adventure_library.sources import (
    LibrarySettings,
    LibrarySource,
    SourceUrlError,
    StoredSource,
    available_sources,
    default_source_id,
    image_origin,
    normalize_source_url,
)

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
        "https://example.org/a/../b",
    ],
)
def test_normalize_source_url_rejects_unusable_urls(raw):
    # Act / Assert
    with pytest.raises(SourceUrlError):
        normalize_source_url(raw)


def test_sources_may_point_to_internal_hosts():
    # Act
    url = normalize_source_url("https://10.0.0.5/lib")

    # Assert: only admins configure sources, so a LAN mirror is fine.
    assert url == "https://10.0.0.5/lib"


def test_available_sources_orders_builtin_then_server():
    # Arrange
    config = LibrarySettings(sources=[StoredSource(id="lan", name="LAN", url=MIRROR)])

    # Act
    sources = available_sources(config)

    # Assert
    assert [(s.id, s.kind) for s in sources] == [
        ("official", "builtin"),
        ("server:lan", "server"),
    ]


def test_admin_can_hide_the_builtin_source():
    # Arrange
    config = LibrarySettings(
        builtin_enabled=False,
        default_source_id="official",
        sources=[StoredSource(id="lan", name="LAN", url=MIRROR)],
    )

    # Act
    sources = available_sources(config)

    # Assert: the hidden default falls back to the first source.
    assert [s.id for s in sources] == ["server:lan"]
    assert default_source_id(config, sources) == "server:lan"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (MIRROR, "https://mirror.example.org"),
        ("https://lan.example.org:8443/lib", "https://lan.example.org:8443"),
        ("https://10.0.0.5/lib", "https://10.0.0.5"),
        ("https://[::1]/lib", None),
        ("http://plain.example.org/lib", None),
    ],
)
def test_image_origin(url, expected):
    # Act / Assert
    assert image_origin(url) == expected


def test_image_origins_lists_each_source_origin_once():
    # Arrange
    config = LibrarySettings(
        sources=[
            StoredSource(id="a", name="A", url=MIRROR),
            StoredSource(id="b", name="B", url=f"{MIRROR}/other"),
            StoredSource(id="c", name="C", url="https://raw.githubusercontent.com/x/y/main"),
        ]
    )

    # Act
    origins = image_origins(config)

    # Assert
    assert origins == ["https://raw.githubusercontent.com", "https://mirror.example.org"]


def test_with_image_origins_extends_only_img_src():
    # Arrange
    html = (
        '<meta http-equiv="Content-Security-Policy" content="default-src \'self\'; '
        "img-src 'self' data: https://raw.githubusercontent.com; font-src 'self'\" />"
    )

    # Act
    result = with_image_origins(
        html, ["https://raw.githubusercontent.com", "https://mirror.example.org"]
    )

    # Assert
    assert (
        "img-src 'self' data: https://raw.githubusercontent.com https://mirror.example.org; "
        "font-src 'self'"
    ) in result
    assert result.count("raw.githubusercontent.com") == 1


def test_with_image_origins_leaves_html_without_csp_alone():
    # Arrange
    html = "<html><head></head></html>"

    # Act / Assert
    assert with_image_origins(html, ["https://mirror.example.org"]) == html


async def test_each_source_has_its_own_cache_and_disk_copy():
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.github.com":
            return httpx.Response(403)
        if request.url.host == "mirror.example.org":
            return httpx.Response(200, json=_index("Mirror", "mirror-quest"))
        return httpx.Response(200, json=_index("Official", "official-quest"))

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    mirror = LibrarySource(id="server:m", name="Mirror", url=MIRROR, kind="server")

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
    source = LibrarySource(id="server:big", name="Big", url=MIRROR, kind="server")

    # Act / Assert
    with pytest.raises(LibraryError, match="exceeds"):
        await LibraryService(client, source).get_library()
