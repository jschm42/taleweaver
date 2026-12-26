"""Media URLs never copy, export or import files that are not media (CWE-22 / CWE-552)."""

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.template_reset import rebuild_template_world
from backend.core.config import settings
from backend.engine.adventures.adventure_exporter import _localize_asset_path
from backend.engine.manifest_apply.apply import (
    _collect_existing_images,
    _collect_existing_variants,
)
from backend.engine.rules.scene_image_variants import normalize_variants
from backend.engine.sessions.session_assets import copy_data_asset_to_session
from backend.engine.sessions.session_importer import _add_world_scenes_and_exits
from backend.models.adventure_template import AdventureTemplate
from backend.models.world_entity import WorldScene
from tests.conftest import TestSessionLocal

SECRETS = ["taleweaver.db", "logs/llm.jsonl", "secret.key", "no_extension"]
OWN = {"night": "/data/adventures/library/t1/own.webp"}
FOREIGN = {"night": "/data/adventures/sessions/s9/foreign.webp"}


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    for name in [*SECRETS, "art.svg", "theme.mp3"]:
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
    return tmp_path


@pytest.mark.parametrize("name", SECRETS)
@pytest.mark.parametrize("prefix", ["/data/", ""])
def test_session_copy_refuses_files_that_are_no_images(data_dir, name, prefix):
    copy_data_asset_to_session("sess", "scenes", f"{prefix}{name}", {})

    copies = [p for p in (data_dir / "adventures").rglob("*") if p.is_file()]
    assert copies == []


def test_session_copy_still_takes_images(data_dir):
    url = copy_data_asset_to_session("sess", "scenes", "/data/art.svg", {})

    assert url.startswith("/data/adventures/sessions/sess/visuals/scenes/")
    assert url.endswith(".svg")


@pytest.mark.parametrize("name", SECRETS)
def test_export_does_not_bundle_other_files(data_dir, name):
    files: dict[str, str] = {}
    _localize_asset_path(f"/data/{name}", str(data_dir), files)
    assert files == {}


@pytest.mark.parametrize("name", ["art.svg", "theme.mp3"])
def test_export_still_bundles_media(data_dir, name):
    files: dict[str, str] = {}
    assert _localize_asset_path(f"/data/{name}", str(data_dir), files) == f"assets/{name}"
    assert len(files) == 1


def test_variants_drop_data_urls_that_are_no_images():
    raw = {"dawn": "/data/taleweaver.db", "dusk": "/data/taleweaver.db?x=.png", **OWN}
    assert normalize_variants(raw) == OWN


async def test_session_import_drops_them(setup_test_db):
    scene = {"id": "S1", "label": "Inn", "image_variants": {"dawn": "/data/taleweaver.db", **OWN}}
    async with TestSessionLocal() as db:
        _add_world_scenes_and_exits(db, [scene], [], None, "s9")
        await db.commit()
        row = (await db.execute(select(WorldScene))).scalars().one()
    assert row.image_variants == OWN


async def test_reset_and_apply_ignore_the_images_of_sessions(setup_test_db):
    """An imported session names the template it came from, whoever imported it."""
    async with TestSessionLocal() as db:
        # Arrange: the session's row comes last and would win
        adventure = AdventureTemplate(
            id="t1", title="T", original_prompt="p",
            original_manifest={"scenes": [{"id": "S1", "label": "Inn"}]},
        )  # fmt: skip
        db.add(adventure)
        for session_id, variants in ((None, OWN), ("s9", FOREIGN)):
            db.add(
                WorldScene(
                    id="S1", label="Inn", description="", template_id="t1", session_id=session_id,
                    image_url=variants["night"], image_variants=variants,
                )
            )  # fmt: skip
            await db.flush()
        await db.commit()

        # Act
        images = await _collect_existing_images(db, "t1")
        variants = await _collect_existing_variants(db, "t1")
        await rebuild_template_world(db, adventure)
        await db.commit()
        row = (
            (await db.execute(select(WorldScene).where(WorldScene.session_id.is_(None))))
            .scalars()
            .one()
        )

    # Assert
    assert images == {"S1": OWN["night"]}
    assert variants == {"S1": OWN}
    assert (row.image_url, row.image_variants) == (OWN["night"], OWN)
