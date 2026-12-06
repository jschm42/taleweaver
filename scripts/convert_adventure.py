"""Converts TaleWeaver adventure files (.adv / .adz) to the current format.

The importer reads older formats on the fly, but the file stays old. This tool writes the
converted file without a database or server: the old protagonist, presets and kit extras become
characters, the version becomes the current one, and every other bundle file is copied
unchanged (``backend/engine/adventures/format_upgrade.py``).

Usage:
  python scripts/convert_adventure.py old.adz                 # writes old-converted.adz
  python scripts/convert_adventure.py old.adz -o new.adz
  python scripts/convert_adventure.py adventures/default/*.adz --in-place
  python scripts/convert_adventure.py adventures/default/*.adz --check   # exit 1 if outdated
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.adventure_format import CURRENT_VERSION, is_version_below  # noqa: E402
from backend.engine.adventures.format_upgrade import (  # noqa: E402
    manifest_version,
    read_file_manifest,
    upgrade_file_bytes,
)

SUFFIXES = {".adv", ".adz"}


def _target(source: Path, args: argparse.Namespace) -> Path:
    if args.in_place:
        return source
    if args.output:
        return Path(args.output)
    return source.with_name(f"{source.stem}-converted{source.suffix}")


def _check(source: Path) -> bool:
    """Prints the file's state; True when it is outdated."""
    version = manifest_version(read_file_manifest(source.read_bytes(), source.suffix == ".adz"))
    outdated = is_version_below(version, CURRENT_VERSION)
    state = "outdated" if outdated else "current"
    print(f"{source}: {version or 'no version'} ({state})")
    return outdated


def _convert(source: Path, args: argparse.Namespace) -> None:
    data = source.read_bytes()
    converted, version = upgrade_file_bytes(data, source.suffix == ".adz")
    if converted is data:
        print(f"{source}: already {version}, nothing to do")
        return
    target = _target(source, args)
    target.write_bytes(converted)
    print(f"{source}: {version} -> {CURRENT_VERSION}, written to {target}")


def _parse() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="+", type=Path, help=".adv or .adz files")
    out = parser.add_mutually_exclusive_group()
    out.add_argument("-o", "--output", help="output file (one input file only)")
    out.add_argument("--in-place", action="store_true", help="overwrite the input files")
    out.add_argument("--check", action="store_true", help="only report; exit 1 if any is old")
    args = parser.parse_args()
    if args.output and len(args.files) > 1:
        parser.error("--output takes exactly one input file")
    bad = [str(path) for path in args.files if path.suffix.lower() not in SUFFIXES]
    if bad:
        parser.error(f"not an .adv / .adz file: {', '.join(bad)}")
    return args


def main() -> int:
    args = _parse()
    failed = outdated = False
    for source in args.files:
        try:
            if args.check:
                outdated = _check(source) or outdated
            else:
                _convert(source, args)
        except (OSError, ValueError) as exc:
            print(f"{source}: {exc}", file=sys.stderr)
            failed = True
    return 2 if failed else int(outdated)


if __name__ == "__main__":
    sys.exit(main())
