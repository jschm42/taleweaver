"""Tests for scripts/build_library.py (build, unpack, and check commands)."""

from __future__ import annotations

import json
import os
import stat
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_library  # noqa: E402

from backend.services.adventure_library.catalog import parse_library  # noqa: E402


def _make_manifest(
    *,
    origin_id: str | None = "0f9a7c3e-5b1d-4c2e-9a77-2d4b1f0e8c11",
    title: str = "Dark Forest",
    version: str = "1.2.0",
    format_version: str = "1.6.0",
    creator: str = "Jane Doe",
    language: str = "en",
    license_name: str = "CC BY-SA 4.0",
    teaser: str = "Something moves between the trees.",
    image_url: str = "assets/cover.jpg",
    age_rating: int | None = 12,
    content_warnings: list[str] | None = None,
) -> dict[str, Any]:
    adventure: dict[str, Any] = {
        "title": title,
        "version": version,
        "creator": creator,
        "language": language,
        "license": license_name,
        "teaser": teaser,
        "image_url": image_url,
    }
    if origin_id is not None:
        adventure["origin_id"] = origin_id
    if age_rating is not None:
        adventure["age_rating"] = age_rating
    if content_warnings is not None:
        adventure["content_warnings"] = content_warnings
    return {"format": "TaleWeaver", "version": format_version, "adventure": adventure}


def _write_unpacked_adventure(
    library_dir: Path,
    slug: str,
    manifest: dict[str, Any],
    assets: dict[str, bytes] | None = None,
) -> Path:
    slug_dir = library_dir / slug
    slug_dir.mkdir(parents=True, exist_ok=True)
    (slug_dir / "adventure.adv").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for rel, content in (assets or {}).items():
        target = slug_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return slug_dir


def _write_adz(
    path: Path,
    manifest: dict[str, Any] | None,
    extra_files: dict[str, bytes] | None = None,
    *,
    symlink_name: str | None = None,
) -> Path:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as arc:
        if manifest is not None:
            arc.writestr("adventure.adv", json.dumps(manifest))
        for name, content in (extra_files or {}).items():
            arc.writestr(name, content)
        if symlink_name is not None:
            info = zipfile.ZipInfo(symlink_name)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            arc.writestr(info, b"/etc/passwd")
    return path


def test_build_generates_valid_library_and_maps_fields(tmp_path: Path):
    # Arrange
    manifest = _make_manifest(content_warnings=["mild_horror"])
    manifest["adventure"]["banner_text"] = "In development"
    assets = {
        "assets/scenes/clearing.jpg": b"scene-bytes",
        "assets/cover.jpg": b"cover-bytes",
    }
    slug_dir = _write_unpacked_adventure(tmp_path, "dark-forest", manifest, assets)
    expected_size = sum(
        (slug_dir / rel).stat().st_size
        for rel in ("adventure.adv", "assets/cover.jpg", "assets/scenes/clearing.jpg")
    )

    # Act
    exit_code = build_library.main(
        ["build", str(tmp_path), "--name", "Custom Lib", "--description", "Group stories."]
    )

    # Assert
    assert exit_code == 0
    raw = json.loads((tmp_path / "library.json").read_text(encoding="utf-8"))
    parsed = parse_library(raw)
    assert parsed.name == "Custom Lib"
    assert parsed.description == "Group stories."
    assert len(parsed.adventures) == 1
    entry = parsed.adventures[0]
    assert entry.id == manifest["adventure"]["origin_id"]
    assert entry.slug == "dark-forest"
    assert entry.author == "Jane Doe"
    assert entry.format_version == "1.6.0"
    assert entry.version == "1.2.0"
    assert entry.cover == "assets/cover.jpg"
    assert entry.age_rating == 12
    assert entry.content_warnings == ["mild_horror"]
    assert entry.banner_text == "In development"
    assert entry.files == ["adventure.adv", "assets/cover.jpg", "assets/scenes/clearing.jpg"]
    assert entry.size_bytes == expected_size


def test_build_preserves_metadata_and_manual_deprecated_flag(tmp_path: Path):
    # Arrange
    oid = "11111111-2222-4333-8444-555555555555"
    _write_unpacked_adventure(tmp_path, "old-story", _make_manifest(origin_id=oid))
    initial = {
        "schema": 1,
        "name": "Existing Name",
        "description": "Existing Desc",
        "adventures": [{"id": oid, "slug": "old-story", "deprecated": True}],
    }
    (tmp_path / "library.json").write_text(json.dumps(initial), encoding="utf-8")

    # Act
    assert build_library.main(["build", str(tmp_path)]) == 0
    preserved = json.loads((tmp_path / "library.json").read_text(encoding="utf-8"))
    assert build_library.main(["build", str(tmp_path), "--name", "Override Name"]) == 0
    overridden = json.loads((tmp_path / "library.json").read_text(encoding="utf-8"))

    # Assert
    assert preserved["name"] == "Existing Name"
    assert preserved["description"] == "Existing Desc"
    assert preserved["adventures"][0]["deprecated"] is True
    assert overridden["name"] == "Override Name"
    assert overridden["description"] == "Existing Desc"


def test_build_dry_run_does_not_write_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    # Arrange
    _write_unpacked_adventure(tmp_path, "one-shot", _make_manifest())

    # Act
    exit_code = build_library.main(["build", str(tmp_path), "--dry-run"])

    # Assert
    assert exit_code == 0
    assert not (tmp_path / "library.json").exists()
    out = json.loads(capsys.readouterr().out)
    assert out["adventures"][0]["slug"] == "one-shot"


@pytest.mark.parametrize(
    ("setup_kind",),
    [
        ("missing_origin",),
        ("duplicate_origin",),
        ("invalid_slug",),
        ("symlink_asset",),
    ],
)
def test_build_rejects_invalid_folders(tmp_path: Path, setup_kind: str):
    # Arrange
    if setup_kind == "missing_origin":
        _write_unpacked_adventure(tmp_path, "no-id", _make_manifest(origin_id=None))
    elif setup_kind == "duplicate_origin":
        _write_unpacked_adventure(tmp_path, "first", _make_manifest(origin_id="same-id"))
        _write_unpacked_adventure(tmp_path, "second", _make_manifest(origin_id="same-id"))
    elif setup_kind == "invalid_slug":
        _write_unpacked_adventure(tmp_path, "Bad_Slug", _make_manifest())
    elif setup_kind == "symlink_asset":
        slug_dir = _write_unpacked_adventure(tmp_path, "linked", _make_manifest())
        assets_dir = slug_dir / "assets"
        assets_dir.mkdir(parents=True)
        outside = tmp_path / "secret.txt"
        outside.write_text("nope", encoding="utf-8")
        os.symlink(outside, assets_dir / "leak.txt")

    # Act
    exit_code = build_library.main(["build", str(tmp_path)])

    # Assert
    assert exit_code == 1
    assert not (tmp_path / "library.json").exists()


def test_unpack_creates_folder_and_rebuilds_index(tmp_path: Path):
    # Arrange
    lib_dir = tmp_path / "lib"
    adz_path = _write_adz(
        tmp_path / "My_Cool_Quest.adz",
        _make_manifest(),
        {"assets/cover.jpg": b"img"},
    )

    # Act
    exit_code = build_library.main(["unpack", str(lib_dir), str(adz_path)])

    # Assert
    assert exit_code == 0
    assert (lib_dir / "my-cool-quest" / "adventure.adv").is_file()
    assert (lib_dir / "my-cool-quest" / "assets" / "cover.jpg").read_bytes() == b"img"
    index = parse_library(json.loads((lib_dir / "library.json").read_text(encoding="utf-8")))
    assert index.adventures[0].slug == "my-cool-quest"


def test_unpack_update_reuses_slug_and_cleans_stale_assets(tmp_path: Path):
    # Arrange
    lib_dir = tmp_path / "lib"
    oid = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
    v1_adz = _write_adz(
        tmp_path / "v1.adz",
        _make_manifest(origin_id=oid, version="1.0.0"),
        {"assets/cover.jpg": b"v1", "assets/old.png": b"stale"},
    )
    v2_adz = _write_adz(
        tmp_path / "renamed-v2.adz",
        _make_manifest(origin_id=oid, version="2.0.0"),
        {"assets/cover.jpg": b"v2"},
    )
    assert build_library.main(["unpack", str(lib_dir), str(v1_adz), "--slug", "custom-slug"]) == 0

    # Act
    refused_code = build_library.main(["unpack", str(lib_dir), str(v2_adz)])
    updated_code = build_library.main(["unpack", str(lib_dir), str(v2_adz), "--overwrite"])

    # Assert
    assert refused_code == 1
    assert updated_code == 0
    assert not (lib_dir / "renamed-v2").exists()
    assert not (lib_dir / "custom-slug" / "assets" / "old.png").exists()
    assert (lib_dir / "custom-slug" / "assets" / "cover.jpg").read_bytes() == b"v2"
    index = parse_library(json.loads((lib_dir / "library.json").read_text(encoding="utf-8")))
    assert len(index.adventures) == 1
    assert index.adventures[0].version == "2.0.0"


def test_unpack_no_index_skips_library_json(tmp_path: Path):
    # Arrange
    lib_dir = tmp_path / "lib"
    adz_path = _write_adz(tmp_path / "story.adz", _make_manifest(), {"assets/cover.jpg": b"img"})

    # Act
    exit_code = build_library.main(["unpack", str(lib_dir), str(adz_path), "--no-index"])

    # Assert
    assert exit_code == 0
    assert (lib_dir / "story" / "adventure.adv").is_file()
    assert not (lib_dir / "library.json").exists()


@pytest.mark.parametrize(
    ("extra_files", "symlink_name"),
    [
        ({"../escape.txt": b"bad"}, None),
        ({"/abs.txt": b"bad"}, None),
        ({"other/file.txt": b"bad"}, None),
        (None, "assets/link.txt"),
    ],
)
def test_unpack_rejects_unsafe_archive_members(
    tmp_path: Path, extra_files: dict[str, bytes] | None, symlink_name: str | None
):
    # Arrange
    lib_dir = tmp_path / "lib"
    adz_path = _write_adz(
        tmp_path / "bad.adz",
        _make_manifest(),
        extra_files,
        symlink_name=symlink_name,
    )

    # Act
    exit_code = build_library.main(["unpack", str(lib_dir), str(adz_path)])

    # Assert
    assert exit_code == 1
    assert not (lib_dir / "bad").exists()
    assert not (tmp_path / "escape.txt").exists()


def test_unpack_rejects_zip_bomb_limits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # Arrange
    lib_dir = tmp_path / "lib"
    adz_path = _write_adz(
        tmp_path / "big.adz", _make_manifest(), {"assets/cover.jpg": b"0123456789"}
    )
    monkeypatch.setattr(build_library, "check_adz_limits", lambda infos: False)

    # Act
    exit_code = build_library.main(["unpack", str(lib_dir), str(adz_path)])

    # Assert
    assert exit_code == 1
    assert not (lib_dir / "big").exists()


def test_check_passes_on_valid_library(tmp_path: Path):
    # Arrange
    _write_unpacked_adventure(
        tmp_path, "valid-story", _make_manifest(), {"assets/cover.jpg": b"cover"}
    )
    assert build_library.main(["build", str(tmp_path)]) == 0

    # Act
    exit_code = build_library.main(["check", str(tmp_path), "--strict"])

    # Assert
    assert exit_code == 0


@pytest.mark.parametrize(
    "mutation",
    [
        "missing_listed_file",
        "origin_mismatch",
        "version_mismatch",
        "age_mismatch",
        "duplicate_id",
        "bad_schema",
        "invalid_entry",
    ],
)
def test_check_fails_on_errors(tmp_path: Path, mutation: str):
    # Arrange
    _write_unpacked_adventure(
        tmp_path, "story-a", _make_manifest(origin_id="id-a"), {"assets/cover.jpg": b"cover"}
    )
    assert build_library.main(["build", str(tmp_path)]) == 0
    index_path = tmp_path / "library.json"
    doc = json.loads(index_path.read_text(encoding="utf-8"))

    if mutation == "missing_listed_file":
        (tmp_path / "story-a" / "assets" / "cover.jpg").unlink()
    elif mutation == "origin_mismatch":
        doc["adventures"][0]["id"] = "wrong-id"
    elif mutation == "version_mismatch":
        doc["adventures"][0]["version"] = "9.9.9"
    elif mutation == "age_mismatch":
        doc["adventures"][0]["age_rating"] = 18
    elif mutation == "duplicate_id":
        _write_unpacked_adventure(
            tmp_path, "story-b", _make_manifest(origin_id="id-a"), {"assets/cover.jpg": b"cover"}
        )
        dup = dict(doc["adventures"][0])
        dup["slug"] = "story-b"
        doc["adventures"].append(dup)
    elif mutation == "bad_schema":
        doc["schema"] = 99
    elif mutation == "invalid_entry":
        doc["adventures"].append({"slug": "BadSlug"})

    index_path.write_text(json.dumps(doc), encoding="utf-8")

    # Act
    exit_code = build_library.main(["check", str(tmp_path)])

    # Assert
    assert exit_code == 1


def test_check_warnings_pass_normally_and_fail_under_strict(tmp_path: Path):
    # Arrange
    _write_unpacked_adventure(
        tmp_path, "story-a", _make_manifest(origin_id="id-a"), {"assets/cover.jpg": b"cover"}
    )
    assert build_library.main(["build", str(tmp_path)]) == 0
    # Add an unlisted asset, an unlisted folder, and alter size_bytes
    (tmp_path / "story-a" / "assets" / "extra.png").write_bytes(b"extra")
    _write_unpacked_adventure(tmp_path, "unlisted-story", _make_manifest(origin_id="id-b"))
    index_path = tmp_path / "library.json"
    doc = json.loads(index_path.read_text(encoding="utf-8"))
    doc["adventures"][0]["size_bytes"] = 1
    index_path.write_text(json.dumps(doc), encoding="utf-8")

    # Act
    normal_code = build_library.main(["check", str(tmp_path)])
    strict_code = build_library.main(["check", str(tmp_path), "--strict"])

    # Assert
    assert normal_code == 0
    assert strict_code == 1
