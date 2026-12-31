"""Corner banner: a short author note on the adventure's portal card."""

from __future__ import annotations

from typing import Any

import pytest

from backend.core.banner_text import normalize_banner_text
from backend.engine.adventures.adventure_exporter import AdventureExporter
from backend.engine.world.world_generator import WorldGenerator
from backend.services.adventure_library.models import LibraryEntry
from tests.test_content_rating import _make_adz_bytes, _minimal_adv_manifest

BANNER = "In development"


async def _import_adz(auth_client, title: str, banner_text: Any) -> str:
    manifest = _minimal_adv_manifest(title=title, origin_id=f"orig-{title}")
    manifest["adventure"]["banner_text"] = banner_text
    res = await auth_client.post(
        "/api/adventures/import/adz",
        files={"file": ("banner.adz", _make_adz_bytes(manifest), "application/zip")},
    )
    assert res.status_code == 200
    return (await _card(auth_client, title))["template_id"]


async def _card(auth_client, title: str) -> dict[str, Any]:
    templates = (await auth_client.get("/api/adventures/templates")).json()
    return next(t for t in templates if t["title"] == title)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (42, None),
        ("  ", None),
        ("  In \n development ", BANNER),
        ("x" * 25, "x" * 20),
        ("x" * 19 + " yz", "x" * 19),
    ],
)
def test_imported_text_becomes_one_short_line(value, expected):
    assert normalize_banner_text(value) == expected


async def test_import_card_and_export_keep_the_banner(auth_client, db_session):
    # Act
    template_id = await _import_adz(auth_client, "Banner Kept", BANNER)
    card = await _card(auth_client, "Banner Kept")
    exported = await AdventureExporter.build_full_manifest(db_session, template_id)

    # Assert
    assert card["banner_text"] == BANNER
    assert exported["adventure"]["banner_text"] == BANNER


async def test_editor_sets_refuses_and_removes_the_banner(auth_client):
    # Arrange
    template_id = await _import_adz(auth_client, "Banner Edited", None)
    url = f"/api/adventures/{template_id}"

    # Act
    stored = await auth_client.patch(url, json={"banner_text": "x" * 20})
    refused = await auth_client.patch(url, json={"banner_text": "x" * 21})
    detail = (await auth_client.get(url)).json()
    removed = await auth_client.patch(url, json={"banner_text": ""})

    # Assert
    assert stored.json()["banner_text"] == "x" * 20
    assert refused.status_code == 422
    assert detail["banner_text"] == "x" * 20
    assert removed.json()["banner_text"] is None


async def test_duplicate_keeps_the_banner(auth_client):
    # Arrange
    template_id = await _import_adz(auth_client, "Banner Cloned", BANNER)

    # Act
    res = await auth_client.post(f"/api/adventures/{template_id}/duplicate")
    templates = (await auth_client.get("/api/adventures/templates")).json()

    # Assert
    assert res.status_code < 300
    clones = [t for t in templates if t["title"].startswith("Banner Cloned")]
    assert [t["banner_text"] for t in clones] == [BANNER, BANNER]


async def test_manifest_apply_keeps_an_unnamed_and_removes_an_emptied_banner(
    auth_client, db_session
):
    # Arrange
    template_id = await _import_adz(auth_client, "Banner Applied", BANNER)
    manifest = _minimal_adv_manifest(title="Banner Applied", origin_id="orig-Banner Applied")

    # Act
    await WorldGenerator.apply_manifest(db_session, template_id, manifest)
    kept = (await _card(auth_client, "Banner Applied"))["banner_text"]
    manifest["adventure"]["banner_text"] = ""
    await WorldGenerator.apply_manifest(db_session, template_id, manifest)
    removed = (await _card(auth_client, "Banner Applied"))["banner_text"]

    # Assert
    assert (kept, removed) == (BANNER, None)


def test_library_entry_clips_the_banner():
    # Act
    entry = LibraryEntry(
        id="a", slug="a", title="A", version="1", files=["adventure.adv"], banner_text="y" * 30
    )

    # Assert
    assert entry.banner_text == "y" * 20
