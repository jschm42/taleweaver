#!/usr/bin/env python3
"""Build, unpack, and validate Talewyrd card repositories (``docs/specs/card_library.md``).

A package folder is zipped in memory and read by the importer's own ``read_package``, so a
repository that passes ``build`` or ``check`` can be imported.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.content_rating import AGE_RATINGS
from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.models import CardDefinition
from backend.engine.cards.packages.content import LoadedPackage
from backend.engine.cards.packages.reader import read_package
from backend.engine.cards.packages.schema import (
    MANIFEST_NAME,
    MAX_PACKAGE_BYTES,
    SUFFIXES,
    PackageError,
    PackageManifest,
)
from backend.services.card_library.catalog import INDEX_FILE, parse_card_library
from backend.services.card_library.models import FOLDERS, CardLibraryEntry
from backend.services.library_core.bundles import zip_files
from backend.services.library_core.remote_index import (
    MAX_INDEX_BYTES,
    SUPPORTED_SCHEMA,
    LibraryError,
)
from scripts.library_build_support import (
    MAX_DESC_LEN,
    MAX_NAME_LEN,
    CheckReport,
    LibraryBuildError,
    is_valid_slug,
    print_report,
    slugify,
    swap_with_backup,
    walk_assets,
)


def _asset_paths(manifest: PackageManifest) -> list[str]:
    """Every image the manifest names, without duplicates."""
    entries = manifest.deck.cards if manifest.deck else []
    paths = [
        manifest.package.cover,
        *(card.image for card in manifest.cards),
        *(entry.image for entry in entries if entry.base),
    ]
    return list(dict.fromkeys(path for path in paths if path))


def _package_dirs(library_dir: Path) -> list[tuple[str, Path]]:
    """``(kind, folder)`` of every unpacked package, decks first."""
    found = []
    for kind, name in FOLDERS.items():
        parent = library_dir / name
        if not parent.is_dir():
            continue
        for child in sorted(parent.iterdir(), key=lambda path: path.name):
            hidden = child.name.startswith(".")
            if not hidden and child.is_dir() and (child / MANIFEST_NAME).exists():
                found.append((kind, child))
    return found


def _label(folder: Path) -> str:
    return f"{folder.parent.name}/{folder.name}"


def _read_folder(
    kind: str, folder: Path, report: CheckReport
) -> tuple[PackageManifest, LoadedPackage, dict[str, bytes]]:
    """The checked package in ``folder``; every problem is a :class:`LibraryBuildError`."""
    label = _label(folder)
    manifest_path = folder / MANIFEST_NAME
    if not is_valid_slug(folder.name):
        raise LibraryBuildError(f"{label}: folder names use a-z, 0-9 and single hyphens")
    if folder.parent.is_symlink() or folder.is_symlink() or manifest_path.is_symlink():
        raise LibraryBuildError(f"{label}: symlinks are not allowed")
    on_disk = walk_assets(folder, label, MANIFEST_NAME)
    try:
        raw = manifest_path.read_bytes()
        manifest = PackageManifest.model_validate_json(raw)
        wanted = _asset_paths(manifest)
        files = {MANIFEST_NAME: raw}
        files |= {path: (folder / path).read_bytes() for path in wanted if path in on_disk}
        package = read_package(zip_files(files, MANIFEST_NAME), folder.name + SUFFIXES[kind])
    except ValueError as exc:
        raise LibraryBuildError(f"{label}: {exc}") from exc
    for path in sorted(set(on_disk) - set(wanted)):
        report.warnings.append(f"{label}: unused file '{path}'")
    return manifest, package, files


def _warn_about_metadata(label: str, package: LoadedPackage, report: CheckReport) -> None:
    info = package.info
    if not info.license:
        report.warnings.append(f"{label}: no license; nobody may share or reuse the content")
    if info.age_rating not in AGE_RATINGS:
        report.warnings.append(
            f"{label}: no age rating of {AGE_RATINGS}; servers hide unrated packages by default"
        )
    unlicensed = [item.card.name for item in package.cards if not item.card.license]
    if unlicensed:
        report.warnings.append(f"{label}: card(s) without a license: {', '.join(unlicensed)}")


def _card_summary(
    card: CardDefinition, count: int = 1, image: str | None = None, origin_id: str | None = None
) -> dict[str, Any]:
    """``origin_id`` is missing for cards of the base set, which are not in the package."""
    summary: dict[str, Any] = {
        "name": card.name,
        "kind": card.kind.value,
        "cost": card.cost,
        "rarity": card.rarity.value,
        "count": count,
    }
    if origin_id:
        summary["origin_id"] = origin_id
    else:
        summary["base"] = True
    if image:
        summary["image"] = image
    return summary


def _summaries(manifest: PackageManifest, package: LoadedPackage) -> list[dict[str, Any]]:
    images = {str(entry.origin_id): entry.image for entry in manifest.cards}
    if package.deck is None:
        return [_card_summary(i.card, 1, images[i.origin_id], i.origin_id) for i in package.cards]
    packed = {item.card.id: item for item in package.cards}
    result = []
    for entry in package.deck.cards:
        if entry.base:
            card = BASE_SET_CARDS[entry.card_id]
            result.append(_card_summary(card, entry.count, entry.image))
            continue
        item = packed[entry.card_id]
        image = images[item.origin_id]
        result.append(_card_summary(item.card, entry.count, image, item.origin_id))
    return result


def _build_entry(kind: str, folder: Path, report: CheckReport) -> dict[str, Any]:
    manifest, package, files = _read_folder(kind, folder, report)
    label = _label(folder)
    _warn_about_metadata(label, package, report)
    size = sum(len(data) for data in files.values())
    if size > MAX_PACKAGE_BYTES:
        raise LibraryBuildError(f"{label}: {size} bytes exceed the limit of {MAX_PACKAGE_BYTES}")
    info = package.info
    entry: dict[str, Any] = {
        "id": str(info.origin_id),
        "kind": kind,
        "slug": folder.name,
        "title": info.title,
        "teaser": info.description,
        "version": info.release,
        "author": info.author,
        "language": info.language,
        "license": info.license,
        "cover": info.cover,
        "format_version": manifest.version,
        "age_rating": info.age_rating,
        "content_warnings": info.content_warnings,
        "size_bytes": size,
        "variant": package.deck.variant.value if package.deck else None,
        "cards": _summaries(manifest, package),
        "files": list(files),
    }
    entry = {key: value for key, value in entry.items() if value not in (None, "", [])}
    CardLibraryEntry.model_validate(entry)
    return entry


def _index_texts(library_dir: Path) -> tuple[str, str]:
    """Name and description of the existing index, so a rebuild keeps them."""
    try:
        payload = json.loads((library_dir / INDEX_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "", ""
    if not isinstance(payload, dict):
        return "", ""
    return str(payload.get("name") or ""), str(payload.get("description") or "")


def _index_document(
    library_dir: Path, name: str | None, description: str | None, report: CheckReport
) -> dict[str, Any]:
    old_name, old_description = _index_texts(library_dir)
    final_name = (old_name if name is None else name).strip()
    final_description = (old_description if description is None else description).strip()
    if len(final_name) > MAX_NAME_LEN or len(final_description) > MAX_DESC_LEN:
        raise LibraryBuildError(f"name/description exceeds {MAX_NAME_LEN}/{MAX_DESC_LEN} chars")
    packages: list[dict[str, Any]] = []
    labels: dict[str, str] = {}
    for kind, folder in _package_dirs(library_dir):
        entry = _build_entry(kind, folder, report)
        if entry["id"] in labels:
            raise LibraryBuildError(
                f"{labels[entry['id']]} and {_label(folder)} have the same origin_id"
            )
        labels[entry["id"]] = _label(folder)
        packages.append(entry)
    document: dict[str, Any] = {"schema": SUPPORTED_SCHEMA}
    if final_name:
        document["name"] = final_name
    if final_description:
        document["description"] = final_description
    return {**document, "packages": packages}


def _serialized(document: dict[str, Any]) -> str:
    text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    if len(text.encode("utf-8")) > MAX_INDEX_BYTES:
        raise LibraryBuildError(f"{INDEX_FILE} exceeds {MAX_INDEX_BYTES} bytes")
    return text


def build_library(
    library_dir: Path,
    *,
    name: str | None = None,
    description: str | None = None,
    dry_run: bool = False,
) -> tuple[dict[str, Any], CheckReport]:
    """Checks every package folder and writes ``card-library.json``."""
    if not library_dir.is_dir():
        raise LibraryBuildError(f"Library directory not found: {library_dir}")
    report = CheckReport()
    document = _index_document(library_dir, name, description, report)
    text = _serialized(document)
    if not dry_run:
        tmp_path = library_dir / f"{INDEX_FILE}.tmp"
        tmp_path.write_text(text, encoding="utf-8", newline="\n")
        os.replace(tmp_path, library_dir / INDEX_FILE)
    return document, report


def _existing_folders(library_dir: Path) -> dict[str, Path]:
    """Folder of every package already in the repository, by ``origin_id``."""
    found: dict[str, Path] = {}
    for _, folder in _package_dirs(library_dir):
        try:
            manifest = PackageManifest.model_validate_json((folder / MANIFEST_NAME).read_bytes())
        except (OSError, ValueError):
            continue
        found.setdefault(str(manifest.package.origin_id), folder)
    return found


def _read_archive(archive: Path) -> tuple[LoadedPackage, dict[str, bytes]]:
    """The checked package and its files: the manifest and the images it names, nothing else."""
    try:
        data = archive.read_bytes()
        package = read_package(data, archive.name)
        with zipfile.ZipFile(io.BytesIO(data)) as zip_file:
            raw = json.loads(zip_file.read(MANIFEST_NAME))
            paths = _asset_paths(PackageManifest.model_validate(raw))
            files = {path: zip_file.read(path) for path in paths}
    except (OSError, PackageError) as exc:
        raise LibraryBuildError(f"{archive.name}: {exc}") from exc
    files[MANIFEST_NAME] = (json.dumps(raw, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    return package, files


def _write_folder(target: Path, files: dict[str, bytes]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{target.name}.tmp-", dir=target.parent))
    try:
        (staging / "assets").mkdir()
        for path, content in files.items():
            (staging / path).write_bytes(content)
        swap_with_backup(staging, target, target.parent)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def unpack_packages(
    library_dir: Path,
    archives: list[Path],
    *,
    slug: str | None = None,
    overwrite: bool = False,
) -> list[str]:
    """Unpacks ``.cardz`` / ``.deckz`` files; a known package goes back into its folder."""
    if slug and (len(archives) > 1 or not is_valid_slug(slug)):
        raise LibraryBuildError("Invalid --slug, or --slug used with several files")
    library_dir.mkdir(parents=True, exist_ok=True)
    existing = _existing_folders(library_dir)
    unpacked = []
    for archive in archives:
        package, files = _read_archive(archive)
        origin_id = str(package.info.origin_id)
        known = existing.get(origin_id)
        name = slug or (known.name if known else slugify(package.info.title))
        if not is_valid_slug(name):
            raise LibraryBuildError(f"{archive.name}: no usable folder name; pass --slug")
        target = library_dir / FOLDERS[package.kind] / name
        if target.exists() and not overwrite:
            raise LibraryBuildError(f"{_label(target)} already exists (pass --overwrite)")
        _write_folder(target, files)
        existing[origin_id] = target
        unpacked.append(_label(target))
    return unpacked


def _compare_entries(stored: list[Any], current: list[dict[str, Any]], report: CheckReport) -> None:
    listed = {str(entry.get("id")): entry for entry in stored if isinstance(entry, dict)}
    actual = {entry["id"]: entry for entry in current}
    for package_id, entry in actual.items():
        if package_id not in listed:
            report.errors.append(f"{entry['slug']}: not listed in {INDEX_FILE}; run build")
        elif listed[package_id] != entry:
            report.errors.append(f"{entry['slug']}: entry is outdated; run build")
    for package_id in sorted(set(listed) - set(actual)):
        report.errors.append(f"{INDEX_FILE}: no package folder for {package_id}")


def check_library(library_dir: Path) -> tuple[CheckReport, int]:
    """Checks every package and whether ``card-library.json`` still describes them."""
    report = CheckReport()
    index_path = library_dir / INDEX_FILE
    if not index_path.is_file() or index_path.is_symlink():
        report.errors.append(f"Missing {INDEX_FILE} in {library_dir}")
        return report, 0
    try:
        stored = json.loads(index_path.read_text(encoding="utf-8"))
        library = parse_card_library(stored)
        document = _index_document(library_dir, None, None, report)
        _serialized(document)
    except (LibraryBuildError, LibraryError, ValueError) as exc:
        report.errors.append(str(exc))
        return report, 0
    if library.skipped:
        report.errors.append(f"{INDEX_FILE}: {library.skipped} broken or repeated entries")
    _compare_entries(stored["packages"], document["packages"], report)
    return report, len(document["packages"])


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build, unpack, and validate Talewyrd card repositories."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    unpack = commands.add_parser("unpack", help="Unpack .cardz/.deckz files and rebuild the index")
    unpack.add_argument("library_dir", type=Path)
    unpack.add_argument("archives", nargs="+", type=Path)
    unpack.add_argument("--slug", help="Folder name (single file only)")
    unpack.add_argument("--overwrite", action="store_true", help="Replace existing folders")
    build = commands.add_parser("build", help=f"Generate {INDEX_FILE}")
    build.add_argument("library_dir", type=Path)
    build.add_argument("--dry-run", action="store_true", help="Print the index without writing it")
    for command in (unpack, build):
        command.add_argument("--name", help=f"Name of the library (max {MAX_NAME_LEN} chars)")
        command.add_argument("--description", help=f"Description (max {MAX_DESC_LEN} chars)")
    check = commands.add_parser("check", help=f"Validate the packages and {INDEX_FILE}")
    check.add_argument("library_dir", type=Path)
    check.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    return parser.parse_args(argv)


def _run_check(args: argparse.Namespace) -> int:
    report, count = check_library(args.library_dir)
    print_report(report)
    print(
        f"Checked {count} package(s): {len(report.errors)} error(s), "
        f"{len(report.warnings)} warning(s)."
    )
    return 1 if report.errors or (args.strict and report.warnings) else 0


def _run_build(args: argparse.Namespace) -> int:
    dry_run = getattr(args, "dry_run", False)
    document, report = build_library(
        args.library_dir, name=args.name, description=args.description, dry_run=dry_run
    )
    print_report(report)
    if dry_run:
        print(_serialized(document), end="")
    else:
        print(f"Wrote {args.library_dir / INDEX_FILE} ({len(document['packages'])} package(s)).")
    return 0


def _run_unpack(args: argparse.Namespace) -> int:
    folders = unpack_packages(
        args.library_dir, args.archives, slug=args.slug, overwrite=args.overwrite
    )
    print(f"Unpacked {', '.join(folders)}.")
    return _run_build(args)


_COMMANDS = {"unpack": _run_unpack, "build": _run_build, "check": _run_check}


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        return _COMMANDS[args.command](args)
    except (LibraryBuildError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
