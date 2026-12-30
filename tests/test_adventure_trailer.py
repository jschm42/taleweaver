"""Trailer: a YouTube link of the adventure, opened by the Trailer button of its portal card."""

from __future__ import annotations

from typing import Any

import pytest

from backend.core.trailer_link import normalize_trailer_url
from backend.engine.adventures.adventure_exporter import AdventureExporter
from backend.engine.world.world_generator import WorldGenerator
from tests.test_content_rating import _make_adz_bytes, _minimal_adv_manifest

WATCH = "https://www.youtube.com/watch?v=S7-gSF_bVRM"
OTHER = "https://www.youtube.com/watch?v=Q656uAwOaLs"


async def _import_adz(auth_client, title: str, trailer_url: Any) -> str:
    manifest = _minimal_adv_manifest(title=title, origin_id=f"orig-{title}")
    manifest["adventure"]["trailer_url"] = trailer_url
    res = await auth_client.post(
        "/api/adventures/import/adz",
        files={"file": ("trailer.adz", _make_adz_bytes(manifest), "application/zip")},
    )
    assert res.status_code == 200
    return (await _card(auth_client, title))["template_id"]


async def _card(auth_client, title: str) -> dict[str, Any]:
    templates = (await auth_client.get("/api/adventures/templates")).json()
    return next(t for t in templates if t["title"] == title)


@pytest.mark.parametrize(
    "url",
    [
        WATCH,
        "http://youtube.com/watch?v=S7-gSF_bVRM&t=10",
        "https://m.youtube.com/watch?list=PL1&v=S7-gSF_bVRM",
        " https://youtu.be/S7-gSF_bVRM?si=tracking ",
        "https://www.youtube.com/shorts/S7-gSF_bVRM",
        "https://www.youtube.com/live/S7-gSF_bVRM",
        "https://www.youtube-nocookie.com/embed/S7-gSF_bVRM",
    ],
)
def test_youtube_links_become_the_watch_address(url):
    assert normalize_trailer_url(url) == WATCH


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        42,
        "javascript:alert(1)//youtu.be/S7-gSF_bVRM",
        "youtu.be/S7-gSF_bVRM",
        "https://example.com/watch?v=S7-gSF_bVRM",
        "https://youtube.com.example.com/watch?v=S7-gSF_bVRM",
        "https://youtube.com@example.com/watch?v=S7-gSF_bVRM",
        "https://www.youtube.com/@channel",
        "https://youtu.be/too-short",
        "https://[broken/watch?v=S7-gSF_bVRM",
        "https://youtu.be/S7-gSF_bVRM?x=" + "a" * 500,
    ],
)
def test_other_values_are_dropped(url):
    assert normalize_trailer_url(url) is None


async def test_import_card_and_export_keep_the_trailer(auth_client, db_session):
    # Act
    template_id = await _import_adz(auth_client, "Trailer Kept", "https://youtu.be/S7-gSF_bVRM")
    card = await _card(auth_client, "Trailer Kept")
    exported = await AdventureExporter.build_full_manifest(db_session, template_id)

    # Assert
    assert card["trailer_url"] == WATCH
    assert exported["adventure"]["trailer_url"] == WATCH


async def test_import_drops_a_foreign_link(auth_client):
    # Act
    await _import_adz(auth_client, "Trailer Foreign", "https://example.com/video")

    # Assert
    assert (await _card(auth_client, "Trailer Foreign"))["trailer_url"] is None


async def test_editor_sets_refuses_and_removes_the_trailer(auth_client):
    # Arrange
    template_id = await _import_adz(auth_client, "Trailer Edited", None)
    url = f"/api/adventures/{template_id}"

    # Act
    stored = await auth_client.patch(url, json={"trailer_url": "https://youtu.be/S7-gSF_bVRM"})
    refused = await auth_client.patch(url, json={"trailer_url": "https://example.com/video"})
    detail = (await auth_client.get(url)).json()
    removed = await auth_client.patch(url, json={"trailer_url": ""})

    # Assert
    assert stored.json()["trailer_url"] == WATCH
    assert refused.status_code == 422
    assert detail["trailer_url"] == WATCH
    assert removed.json()["trailer_url"] is None


async def test_duplicate_keeps_the_trailer(auth_client):
    # Arrange
    template_id = await _import_adz(auth_client, "Trailer Cloned", WATCH)

    # Act
    res = await auth_client.post(f"/api/adventures/{template_id}/duplicate")
    templates = (await auth_client.get("/api/adventures/templates")).json()

    # Assert
    assert res.status_code < 300
    clones = [t for t in templates if t["title"].startswith("Trailer Cloned")]
    assert [t["trailer_url"] for t in clones] == [WATCH, WATCH]


async def test_manifest_apply_replaces_the_trailer_only_when_it_names_one(auth_client, db_session):
    # Arrange
    template_id = await _import_adz(auth_client, "Trailer Applied", WATCH)
    manifest = _minimal_adv_manifest(title="Trailer Applied", origin_id="orig-Trailer Applied")

    # Act
    await WorldGenerator.apply_manifest(db_session, template_id, manifest)
    kept = (await _card(auth_client, "Trailer Applied"))["trailer_url"]
    manifest["adventure"]["trailer_url"] = OTHER
    await WorldGenerator.apply_manifest(db_session, template_id, manifest)
    replaced = (await _card(auth_client, "Trailer Applied"))["trailer_url"]

    # Assert
    assert (kept, replaced) == (WATCH, OTHER)
