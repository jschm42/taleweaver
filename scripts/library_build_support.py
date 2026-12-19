"""Shared by ``build_library.py`` and ``build_card_library.py``: slugs, assets, reports."""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.services.library_core.paths import ASSETS_DIR, SLUG_PATTERN, is_package_path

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


def is_valid_slug(slug: str) -> bool:
    return bool(slug and len(slug) <= MAX_SLUG_LEN and _SLUG_RX.fullmatch(slug))


def slugify(raw: str) -> str:
    return _NON_ALNUM_RX.sub("-", raw.lower()).strip("-")[:MAX_SLUG_LEN].rstrip("-")


def _assert_no_symlinks(root_path: Path, names: list[str], slug_dir: Path, slug: str) -> None:
    for item in names:
        if (root_path / item).is_symlink():
            raise LibraryBuildError(f"{slug}: symlink '{(root_path / item).relative_to(slug_dir)}'")


def walk_assets(slug_dir: Path, slug: str, manifest_name: str) -> list[str]:
    """Sorted relative paths of every file below ``assets/``; symlinks are refused."""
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
            if not is_package_path(rel, manifest_name):
                raise LibraryBuildError(f"{slug}: unsafe asset path '{rel}'")
            found.append(rel)
    return sorted(found)


def swap_with_backup(staging: Path, target_dir: Path, library_root: Path) -> None:
    """Replaces ``target_dir`` with ``staging``; a failure keeps the old folder."""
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


def print_report(report: CheckReport) -> None:
    for msg in report.warnings:
        print(f"WARNING: {msg}", file=sys.stderr)
    for msg in report.errors:
        print(f"ERROR: {msg}", file=sys.stderr)
