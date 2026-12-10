"""Converting old adventure files to the current format (``format_upgrade``, the CLI, the
import notice)."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest
from httpx import AsyncClient

from backend.core.adventure_format import CURRENT_VERSION
from backend.engine.adventures.format_upgrade import (
    FormatUpgradeError,
    import_notice,
    read_file_manifest,
    upgrade_file_bytes,
    upgrade_manifest,
)
from tests.server_settings_helpers import seed_server_settings

ROOT = Path(__file__).resolve().parent.parent
PORTRAIT = "assets/hero_portrait.jpg"


def _legacy_manifest(version: str = "1.5.0") -> dict:
    return {
        "format": "TaleWeaver",
        "version": version,
        "title": "Old Format Quest",
        "adventure": {
            "title": "Old Format Quest",
            "character_presets": [{"id": "MIRA", "name": "Mira", "tags": ["thief"]}],
            "character_selection": {"mode": "choose", "default_tags": ["brave"]},
            "starting_kit_extras": [{"tag": "thief", "inventory": ["LOCKPICK"]}],
        },
        "protagonist": {
            "name": "Aric",
            "profile_image": PORTRAIT,
            "max_hp": 90,
            "inventory": ["TORCH"],
            "equipment": {"MainHand": "SWORD"},
            "stats": {"talents": []},
        },
        "start_scene_id": "ROOM_A",
        "scenes": [{"id": "ROOM_A", "name": "Room A", "description": "First room"}],
        "exits": [],
        "npcs": [],
        "objects": [],
    }


def _adz(manifest: dict) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as bundle:
        bundle.writestr("adventure.adv", json.dumps(manifest))
        bundle.writestr(PORTRAIT, b"portrait-bytes")
    return out.getvalue()


def test_legacy_manifest_becomes_a_roster() -> None:
    # Act
    result = upgrade_manifest(_legacy_manifest())

    # Assert
    block = result["adventure"]
    characters = {c["id"]: c for c in block["character_presets"]}
    assert result["version"] == CURRENT_VERSION
    assert list(characters) == ["HERO", "MIRA"]
    assert characters["HERO"]["profile_image"] == PORTRAIT
    assert characters["HERO"]["tags"] == ["brave"]
    assert characters["MIRA"]["starting_inventory"] == ["TORCH", "LOCKPICK"]
    assert characters["MIRA"]["starting_equipment"] == {"MainHand": "SWORD"}
    assert block["character_selection"]["roster_version"] == 2
    assert "starting_kit_extras" not in block
    assert result["protagonist"]["name"] == "Aric"


def test_current_manifest_is_unchanged() -> None:
    # Arrange
    current = upgrade_manifest(_legacy_manifest())

    # Act / Assert
    assert upgrade_manifest(current) == current


@pytest.mark.parametrize(
    "manifest",
    [
        _legacy_manifest("1.2"),
        {**_legacy_manifest(), "type": "SESSION_BUNDLE"},
        {**_legacy_manifest(), "version": ""},
    ],
)
def test_unconvertible_manifests_are_refused(manifest: dict) -> None:
    with pytest.raises(FormatUpgradeError):
        upgrade_manifest(manifest)


def test_bundle_keeps_its_assets() -> None:
    # Arrange
    data = _adz(_legacy_manifest())

    # Act
    converted, version = upgrade_file_bytes(data, is_adz=True)

    # Assert
    assert version == "1.5.0"
    with zipfile.ZipFile(io.BytesIO(converted)) as bundle:
        assert bundle.read(PORTRAIT) == b"portrait-bytes"
    manifest = read_file_manifest(converted, is_adz=True)
    assert manifest["version"] == CURRENT_VERSION
    assert upgrade_file_bytes(converted, is_adz=True)[0] is converted


def test_import_notice_names_the_old_version() -> None:
    assert import_notice(_legacy_manifest()) == {
        "converted_from": "1.5.0",
        "format_version": CURRENT_VERSION,
    }
    assert import_notice(upgrade_manifest(_legacy_manifest())) == {}
    assert import_notice({**_legacy_manifest(), "type": "SESSION_BUNDLE"}) == {}


def _run_cli(monkeypatch: pytest.MonkeyPatch, *args: str) -> int:
    spec = importlib.util.spec_from_file_location(
        "convert_adventure", ROOT / "scripts" / "convert_adventure.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(sys, "argv", ["convert_adventure.py", *args])
    return module.main()


def test_cli_converts_a_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    source = tmp_path / "old.adz"
    source.write_bytes(_adz(_legacy_manifest()))

    # Act
    check_code = _run_cli(monkeypatch, str(source), "--check")
    convert_code = _run_cli(monkeypatch, str(source))

    # Assert
    assert check_code == 1
    assert convert_code == 0
    target = tmp_path / "old-converted.adz"
    assert read_file_manifest(target.read_bytes(), is_adz=True)["version"] == CURRENT_VERSION
    assert read_file_manifest(source.read_bytes(), is_adz=True)["version"] == "1.5.0"


def test_bundled_default_adventures_are_current() -> None:
    for path in (ROOT / "adventures" / "default").glob("*.adz"):
        manifest = read_file_manifest(path.read_bytes(), is_adz=True)
        assert manifest["version"] == CURRENT_VERSION, path.name


@pytest.mark.asyncio
async def test_import_reports_the_conversion(auth_client: AsyncClient, db_session) -> None:
    # Arrange: legacy 1.5.0 manifests are unrated; allow unrated imports for this conversion check.
    await seed_server_settings(
        db_session, library_settings={"max_age_rating": 12, "allow_unrated": True}
    )
    await db_session.commit()

    # Act
    resp = await auth_client.post(
        "/api/adventures/import/adz",
        files={"file": ("old.adz", _adz(_legacy_manifest()), "application/zip")},
    )

    # Assert
    assert resp.status_code == 200, resp.text
    assert resp.json()["converted_from"] == "1.5.0"
    assert resp.json()["format_version"] == CURRENT_VERSION
