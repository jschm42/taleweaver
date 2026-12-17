#!/usr/bin/env python3
"""Build, unpack, and validate custom TaleWeaver adventure library repositories."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.adventure_format import is_deprecated_version, validate_manifest_version
from backend.core.adventure_identity import manifest_origin_id
from backend.core.config import settings
from backend.core.content_rating import manifest_age_rating, manifest_content_warnings
from backend.engine.adventures.adventure_import_support import check_adz_limits
from backend.services.adventure_library.catalog import (
    INDEX_FILE,
    MAX_INDEX_BYTES,
    SUPPORTED_SCHEMA,
    LibraryError,
    parse_library,
)
from backend.services.adventure_library.format_probe import HEADER_BYTES, parse_format_version
from backend.services.adventure_library.models import (
    ASSETS_DIR,
    BLUEPRINT_NAME,
    SLUG_PATTERN,
    LibraryEntry,
    is_safe_member_path,
)

MAX_NAME_LEN, MAX_DESC_LEN, MAX_SLUG_LEN = 80, 500, 64
_SLUG_RX = re.compile(SLUG_PATTERN)
_NON_ALNUM_RX = re.compile(r"[^a-z0-9]+")


class LibraryBuildError(Exception):
    """Raised when building or unpacking a library fails."""


@dataclass
class CheckReport:
    """Collects validation errors and warnings."""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _is_valid_slug(slug: str) -> bool:
    return bool(slug and len(slug) <= MAX_SLUG_LEN and _SLUG_RX.fullmatch(slug))


def _slugify(raw: str) -> str:
    return _NON_ALNUM_RX.sub("-", raw.lower()).strip("-")[:MAX_SLUG_LEN].rstrip("-")


def _iter_adventure_dirs(library_dir: Path) -> list[Path]:
    return [
        p
        for p in sorted(library_dir.iterdir(), key=lambda x: x.name)
        if not p.name.startswith(".") and p.is_dir() and (p / BLUEPRINT_NAME).exists()
    ]


def _read_manifest_file(path: Path) -> tuple[bytes, dict[str, Any]]:
    raw = path.read_bytes()
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("manifest root must be a JSON object")
    validate_manifest_version(payload)
    return raw, payload


def _load_existing_index(index_path: Path) -> tuple[str, str, set[str]]:
    if not index_path.is_file() or index_path.is_symlink():
        return "", "", set()
    try:
        payload = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "", "", set()
    if not isinstance(payload, dict):
        return "", "", set()
    name = str(payload.get("name") or "").strip()[:MAX_NAME_LEN]
    desc = str(payload.get("description") or "").strip()[:MAX_DESC_LEN]
    dep = {
        str(x["id"])
        for x in (payload.get("adventures") or [])
        if isinstance(x, dict) and x.get("deprecated") is True and x.get("id")
    }
    return name, desc, dep


def _assert_no_symlinks(root_path: Path, names: list[str], slug_dir: Path, slug: str) -> None:
    for item in names:
        if (root_path / item).is_symlink():
            raise LibraryBuildError(f"{slug}: symlink '{(root_path / item).relative_to(slug_dir)}'")


def _walk_assets(slug_dir: Path, slug: str) -> list[str]:
    assets_dir = slug_dir / ASSETS_DIR
    if assets_dir.is_symlink():
        raise LibraryBuildError(f"{slug}/{ASSETS_DIR}: symlinks are not allowed")
    if not assets_dir.is_dir():
        return []
    found: list[str] = []
    for root, dirs, names in os.walk(assets_dir, followlinks=False):
        rp = Path(root)
        _assert_no_symlinks(rp, [*dirs, *names], slug_dir, slug)
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(n for n in names if not n.startswith(".")):
            rel = (rp / name).relative_to(slug_dir).as_posix()
            if not is_safe_member_path(rel):
                raise LibraryBuildError(f"{slug}: unsafe asset path '{rel}'")
            found.append(rel)
    return sorted(found)


def _collect_folder_files(slug_dir: Path, slug: str, report: CheckReport) -> list[str]:
    if (slug_dir / BLUEPRINT_NAME).is_symlink():
        raise LibraryBuildError(f"{slug}/{BLUEPRINT_NAME}: symlinks are not allowed")
    for child in sorted(slug_dir.iterdir(), key=lambda p: p.name):
        if not child.name.startswith(".") and child.name not in {BLUEPRINT_NAME, ASSETS_DIR}:
            report.warnings.append(f"{slug}: unexpected entry '{child.name}' outside assets/")
    return [BLUEPRINT_NAME, *_walk_assets(slug_dir, slug)]


def _build_entry(slug_dir: Path, deprecated_ids: set[str], report: CheckReport) -> dict[str, Any]:
    slug = slug_dir.name
    if not _is_valid_slug(slug) or slug_dir.is_symlink():
        raise LibraryBuildError(f"Invalid or symlinked folder slug '{slug}'")

    raw_bytes, manifest = _read_manifest_file(slug_dir / BLUEPRINT_NAME)
    if parse_format_version(raw_bytes[:HEADER_BYTES]) is None:
        report.warnings.append(f"{slug}: version unreadable in first {HEADER_BYTES} bytes")
    adv = manifest.get("adventure")
    if not isinstance(adv, dict):
        raise LibraryBuildError(f"{slug}: missing 'adventure' object")

    entry_id = manifest_origin_id(manifest)
    title = str(adv.get("title") or "").strip()
    if not entry_id or not title:
        raise LibraryBuildError(f"{slug}: missing adventure.origin_id or adventure.title")
    version = str(adv.get("version") or "").strip()
    if not version:
        report.warnings.append(f"{slug}: missing adventure.version; defaulting to '1.0.0'")
        version = "1.0.0"

    files = _collect_folder_files(slug_dir, slug, report)
    size_bytes = sum((slug_dir / rel).stat().st_size for rel in files)
    if size_bytes > settings.ADVENTURE_DOWNLOAD_MAX_BYTES:
        cap = settings.ADVENTURE_DOWNLOAD_MAX_BYTES
        report.warnings.append(f"{slug}: size {size_bytes} exceeds cap {cap}")

    fmt_ver = str(manifest.get("version") or "").strip()
    entry: dict[str, Any] = {
        "id": entry_id,
        "slug": slug,
        "title": title,
        "version": version,
        "size_bytes": size_bytes,
        "files": files,
    }
    opt_map = (
        ("teaser", "teaser"),
        ("author", "creator"),
        ("language", "language"),
        ("license", "license"),
    )
    for dst, key in opt_map:
        val = str(adv.get(key) or "").strip()
        if val:
            entry[dst] = val
    if fmt_ver:
        entry["format_version"] = fmt_ver
    if is_deprecated_version(fmt_ver) or entry_id in deprecated_ids:
        entry["deprecated"] = True
    if (age := manifest_age_rating(manifest)) is not None:
        entry["age_rating"] = age
    if warns := manifest_content_warnings(manifest):
        entry["content_warnings"] = warns

    cover = str(adv.get("image_url") or "").strip()
    if cover and is_safe_member_path(cover) and cover in files:
        entry["cover"] = cover
    elif cover:
        report.warnings.append(f"{slug}: cover '{cover}' not in assets/; omitting cover")

    LibraryEntry.model_validate(entry)
    return entry


def build_library(
    library_dir: Path,
    *,
    name: str | None = None,
    description: str | None = None,
    dry_run: bool = False,
) -> tuple[dict[str, Any], CheckReport]:
    """Scan unpacked folders in ``library_dir`` and write ``library.json``."""
    if not library_dir.is_dir():
        raise LibraryBuildError(f"Library directory not found: {library_dir}")

    report = CheckReport()
    index_path = library_dir / INDEX_FILE
    old_name, old_desc, deprecated_ids = _load_existing_index(index_path)
    final_name = old_name if name is None else name.strip()
    final_desc = old_desc if description is None else description.strip()
    if len(final_name) > MAX_NAME_LEN or len(final_desc) > MAX_DESC_LEN:
        raise LibraryBuildError(f"name/description exceeds {MAX_NAME_LEN}/{MAX_DESC_LEN} chars")

    entries: list[dict[str, Any]] = []
    seen_ids: dict[str, str] = {}
    for child in _iter_adventure_dirs(library_dir):
        entry = _build_entry(child, deprecated_ids, report)
        if entry["id"] in seen_ids:
            raise LibraryBuildError(
                f"Duplicate id '{entry['id']}' in '{seen_ids[entry['id']]}' and '{entry['slug']}'"
            )
        seen_ids[entry["id"]] = entry["slug"]
        entries.append(entry)

    doc: dict[str, Any] = {"schema": SUPPORTED_SCHEMA}
    if final_name:
        doc["name"] = final_name
    if final_desc:
        doc["description"] = final_desc
    doc["adventures"] = entries

    parse_library(doc)
    serialized = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    if len(serialized.encode("utf-8")) > MAX_INDEX_BYTES:
        raise LibraryBuildError(f"{INDEX_FILE} exceeds {MAX_INDEX_BYTES} byte limit")
    if not dry_run:
        tmp_path = index_path.with_name(f"{INDEX_FILE}.tmp")
        tmp_path.write_text(serialized, encoding="utf-8")
        os.replace(tmp_path, index_path)
    return doc, report


def _existing_origin_slugs(library_dir: Path) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for child in _iter_adventure_dirs(library_dir):
        try:
            _, manifest = _read_manifest_file(child / BLUEPRINT_NAME)
        except (OSError, ValueError):
            continue
        if oid := manifest_origin_id(manifest):
            mapping.setdefault(oid, child.name)
    return mapping


def _swap_with_backup(staging: Path, target_dir: Path, library_root: Path) -> None:
    if not target_dir.exists():
        os.replace(staging, target_dir)
        return
    backup = Path(tempfile.mkdtemp(prefix=f".{target_dir.name}.bak-", dir=library_root))
    backup.rmdir()
    os.replace(target_dir, backup)
    try:
        os.replace(staging, target_dir)
    except OSError:
        if not target_dir.exists() and backup.exists():
            os.replace(backup, target_dir)
        raise
    shutil.rmtree(backup)


def _safe_extract_members(
    archive: zipfile.ZipFile, members: list[zipfile.ZipInfo], target_dir: Path, library_root: Path
) -> None:
    staging = Path(tempfile.mkdtemp(prefix=f".{target_dir.name}.tmp-", dir=library_root))
    stage_root = staging.resolve()
    try:
        for info in members:
            dest = (stage_root / info.filename).resolve()
            if not dest.is_relative_to(stage_root):
                raise LibraryBuildError(f"Member '{info.filename}' escapes staging dir")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.read(info.filename))
        _swap_with_backup(staging, target_dir, library_root)
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def _extract_archive(
    arc: zipfile.ZipFile,
    adz_path: Path,
    root: Path,
    slugs: dict[str, str],
    *,
    explicit_slug: str | None,
    overwrite: bool,
) -> str:
    infos = arc.infolist()
    if not check_adz_limits(infos):
        raise LibraryBuildError("archive failed size/zip-bomb checks")
    members = [i for i in infos if not i.is_dir()]
    for info in members:
        if stat.S_ISLNK(info.external_attr >> 16) or not is_safe_member_path(info.filename):
            raise LibraryBuildError(f"unsafe archive member '{info.filename}'")
    if not any(i.filename == BLUEPRINT_NAME for i in members):
        raise LibraryBuildError(f"missing {BLUEPRINT_NAME}")
    manifest = json.loads(arc.read(BLUEPRINT_NAME).decode("utf-8"))
    validate_manifest_version(manifest)
    oid = manifest_origin_id(manifest)
    if not oid:
        raise LibraryBuildError("missing adventure.origin_id; export from TaleWeaver first")
    adv = manifest.get("adventure") if isinstance(manifest.get("adventure"), dict) else {}
    slug = (
        explicit_slug
        or slugs.get(oid)
        or _slugify(adz_path.stem)
        or _slugify(str(adv.get("title") or ""))
    )
    if not _is_valid_slug(slug):
        raise LibraryBuildError(f"invalid slug '{slug}'; pass --slug explicitly")
    target = (root / slug).resolve()
    if target.parent != root:
        raise LibraryBuildError(f"slug '{slug}' escapes library directory")
    if target.exists() and not overwrite:
        raise LibraryBuildError(f"target '{slug}/' already exists (pass --overwrite)")
    _safe_extract_members(arc, members, target, root)
    slugs[oid] = slug
    return slug


def _unpack_one(
    adz_path: Path, root: Path, slugs: dict[str, str], *, explicit_slug: str | None, overwrite: bool
) -> str:
    if not adz_path.is_file():
        raise LibraryBuildError(f"Archive not found: {adz_path}")
    try:
        with zipfile.ZipFile(adz_path, "r") as arc:
            return _extract_archive(
                arc, adz_path, root, slugs, explicit_slug=explicit_slug, overwrite=overwrite
            )
    except (zipfile.BadZipFile, UnicodeDecodeError, ValueError, OSError) as exc:
        raise LibraryBuildError(f"{adz_path.name}: {exc}") from exc


def unpack_archives(
    library_dir: Path,
    adz_files: list[Path],
    *,
    explicit_slug: str | None = None,
    overwrite: bool = False,
    rebuild_index: bool = True,
    name: str | None = None,
    description: str | None = None,
) -> tuple[list[str], CheckReport | None]:
    """Unpack ``.adz`` files into ``library_dir/<slug>/`` and optionally rebuild ``library.json``."""
    if explicit_slug and (len(adz_files) > 1 or not _is_valid_slug(explicit_slug)):
        raise LibraryBuildError("Invalid --slug or used with multiple .adz files")
    library_dir.mkdir(parents=True, exist_ok=True)
    root = library_dir.resolve()
    existing = _existing_origin_slugs(root)
    slugs = [
        _unpack_one(p, root, existing, explicit_slug=explicit_slug, overwrite=overwrite)
        for p in adz_files
    ]
    if not rebuild_index:
        return slugs, None
    _, report = build_library(root, name=name, description=description)
    return slugs, report


def _load_checked_index(library_dir: Path, report: CheckReport) -> dict[str, Any] | None:
    index_path = library_dir / INDEX_FILE
    if not index_path.is_file() or index_path.is_symlink():
        report.errors.append(f"Missing {INDEX_FILE} in {library_dir}")
        return None
    raw = index_path.read_bytes()
    if len(raw) > MAX_INDEX_BYTES:
        report.errors.append(f"{INDEX_FILE} is {len(raw)} bytes (limit {MAX_INDEX_BYTES})")
        return None
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        report.errors.append(f"{INDEX_FILE}: invalid JSON ({exc})")
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("adventures"), list):
        report.errors.append(f"{INDEX_FILE}: must be a JSON object with an 'adventures' list")
        return None
    if payload.get("schema") != SUPPORTED_SCHEMA:
        report.errors.append(f"{INDEX_FILE}: unsupported schema {payload.get('schema')!r}")
    for key, limit in (("name", MAX_NAME_LEN), ("description", MAX_DESC_LEN)):
        val = payload.get(key)
        if val is not None and (not isinstance(val, str) or len(val) > limit):
            report.errors.append(f"{INDEX_FILE}: '{key}' must be a string <= {limit} chars")
    return payload


def _check_entry(entry: LibraryEntry, slug_dir: Path, root: Path, report: CheckReport) -> None:
    if slug_dir.is_symlink() or not slug_dir.is_dir() or slug_dir.resolve().parent != root:
        report.errors.append(f"{entry.slug}: directory missing, symlinked, or outside root")
        return
    total = 0
    for rel in entry.files:
        member = slug_dir / rel
        if (
            member.is_symlink()
            or not member.is_file()
            or not member.resolve().is_relative_to(slug_dir.resolve())
        ):
            report.errors.append(f"{entry.slug}: listed file invalid or missing: {rel}")
            continue
        total += member.stat().st_size
    if entry.cover:
        cp = slug_dir / entry.cover
        if cp.is_symlink() or not cp.is_file():
            report.errors.append(f"{entry.slug}: cover image missing: {entry.cover}")
        elif entry.cover not in entry.files:
            report.warnings.append(f"{entry.slug}: cover '{entry.cover}' not listed in 'files'")
    try:
        disk_assets = set(_walk_assets(slug_dir, entry.slug))
    except LibraryBuildError as exc:
        report.errors.append(str(exc))
        disk_assets = set()
    for rel in sorted(disk_assets - set(entry.files)):
        report.warnings.append(f"{entry.slug}: unlisted file in {ASSETS_DIR}/: {rel}")

    manifest_path = slug_dir / BLUEPRINT_NAME
    if not manifest_path.is_file() or manifest_path.is_symlink():
        return
    try:
        raw_bytes, manifest = _read_manifest_file(manifest_path)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        report.errors.append(f"{entry.slug}/{BLUEPRINT_NAME}: {exc}")
        return
    if manifest_origin_id(manifest) != entry.id:
        report.errors.append(f"{entry.slug}: id '{entry.id}' mismatches manifest origin_id")
    adv = manifest.get("adventure") if isinstance(manifest.get("adventure"), dict) else {}
    adv_ver = str(adv.get("version") or "").strip()
    if adv_ver and adv_ver != entry.version:
        report.errors.append(f"{entry.slug}: version '{entry.version}' mismatches '{adv_ver}'")
    if manifest_age_rating(manifest) != entry.age_rating:
        report.errors.append(f"{entry.slug}: age_rating {entry.age_rating!r} mismatches manifest")
    if manifest_content_warnings(manifest) != entry.content_warnings:
        report.warnings.append(f"{entry.slug}: content_warnings differ from manifest")
    if not entry.format_version and parse_format_version(raw_bytes[:HEADER_BYTES]) is None:
        report.warnings.append(f"{entry.slug}: format_version omitted and unreadable in header")
    if entry.size_bytes != total:
        report.warnings.append(f"{entry.slug}: size_bytes {entry.size_bytes} != {total} on disk")
    if total > settings.ADVENTURE_DOWNLOAD_MAX_BYTES:
        report.warnings.append(
            f"{entry.slug}: size {total} exceeds cap {settings.ADVENTURE_DOWNLOAD_MAX_BYTES}"
        )


def check_library(library_dir: Path) -> tuple[CheckReport, int]:
    """Validate ``library.json`` and every referenced adventure folder under ``library_dir``."""
    report = CheckReport()
    if not library_dir.is_dir():
        report.errors.append(f"Library directory not found: {library_dir}")
        return report, 0
    root = library_dir.resolve()
    payload = _load_checked_index(root, report)
    if payload is None:
        return report, 0

    seen_ids: dict[str, int] = {}
    seen_slugs: dict[str, int] = {}
    valid: list[LibraryEntry] = []
    for idx, raw_entry in enumerate(payload["adventures"]):
        try:
            entry = LibraryEntry.model_validate(raw_entry)
        except Exception as exc:
            report.errors.append(f"adventures[{idx}]: {exc}")
            continue
        if entry.id in seen_ids:
            report.errors.append(
                f"Duplicate id '{entry.id}' at index {seen_ids[entry.id]} and {idx}"
            )
        if entry.slug in seen_slugs:
            report.errors.append(
                f"Duplicate slug '{entry.slug}' at index {seen_slugs[entry.slug]} and {idx}"
            )
        seen_ids.setdefault(entry.id, idx)
        seen_slugs.setdefault(entry.slug, idx)
        valid.append(entry)

    for entry in valid:
        _check_entry(entry, root / entry.slug, root, report)
    listed = {e.slug for e in valid}
    for child in _iter_adventure_dirs(root):
        if child.name not in listed:
            report.warnings.append(
                f"Unlisted adventure folder '{child.name}/' is not in {INDEX_FILE}"
            )
    return report, len(payload["adventures"])


def _print_report(report: CheckReport) -> None:
    for msg in report.warnings:
        print(f"WARNING: {msg}", file=sys.stderr)
    for msg in report.errors:
        print(f"ERROR: {msg}", file=sys.stderr)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build, unpack, and validate TaleWeaver libraries."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    pb = sub.add_parser("build", help="Generate library.json from unpacked folders")
    pb.add_argument("library_dir", type=Path)
    pb.add_argument("--name", help="Library display name (max 80 chars)")
    pb.add_argument("--description", help="Library description (max 500 chars)")
    pb.add_argument("--dry-run", action="store_true", help="Print JSON without writing")

    pu = sub.add_parser("unpack", help="Unpack .adz files and rebuild library.json")
    pu.add_argument("library_dir", type=Path)
    pu.add_argument("adz_files", nargs="+", type=Path)
    pu.add_argument("--slug", help="Override target folder slug (single .adz only)")
    pu.add_argument("--overwrite", action="store_true", help="Replace existing adventure folder")
    pu.add_argument("--no-index", action="store_true", help="Skip rebuilding library.json")
    pu.add_argument("--name", help="Library display name (max 80 chars)")
    pu.add_argument("--description", help="Library description (max 500 chars)")

    pc = sub.add_parser("check", help="Validate library.json and adventure folders")
    pc.add_argument("library_dir", type=Path)
    pc.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        if args.command == "build":
            doc, report = build_library(
                args.library_dir, name=args.name, description=args.description, dry_run=args.dry_run
            )
            _print_report(report)
            msg = f"Wrote {args.library_dir / INDEX_FILE} ({len(doc['adventures'])} adventure(s))."
            print(json.dumps(doc, indent=2, ensure_ascii=False) if args.dry_run else msg)
            return 0
        if args.command == "unpack":
            slugs, report = unpack_archives(
                args.library_dir,
                args.adz_files,
                explicit_slug=args.slug,
                overwrite=args.overwrite,
                rebuild_index=not args.no_index,
                name=args.name,
                description=args.description,
            )
            if report:
                _print_report(report)
            print(f"Unpacked {len(slugs)} adventure(s): {', '.join(slugs)}.")
            return 0
        report, count = check_library(args.library_dir)
        _print_report(report)
        failed = bool(report.errors) or (args.strict and bool(report.warnings))
        print(
            f"Checked {count} entry/entries: {len(report.errors)} error(s), {len(report.warnings)} warning(s)."
        )
        return 1 if failed else 0
    except (LibraryBuildError, LibraryError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
