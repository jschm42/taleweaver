"""Collect the license texts of the Python packages that a packaged TaleWeaver ships.

    python scripts/third_party_notices.py --check              # exit 1 on a license problem
    python scripts/third_party_notices.py --append <file>      # add the texts to a notices file

The package metadata alone is not enough: prebuilt packages may contain libraries under another
license (docs/licenses.md), so ``--check`` also looks at the names of the bundled files.
"""

import argparse
import re
import sys
import tomllib
from importlib.metadata import Distribution, distribution
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXTRA_TEXTS_DIR = PROJECT_ROOT / "licenses"
SEPARATOR = "=" * 80

_LICENSE_FILE_RE = re.compile(r"licen[sc]e|copying|notice", re.IGNORECASE)
_CODE_SUFFIXES = {".py", ".pyc", ".pyi"}
# "LGPL" does not match: it allows bundling as a separate library.
_COPYLEFT_RE = re.compile(r"\bA?GPL|(?<!Lesser )General Public License", re.IGNORECASE)
# Libraries under the GPL (x264, x265, FFmpeg built with them) or a proprietary license.
_BLOCKED_LIBRARY_RE = re.compile(
    r"^(lib)?(x26[45]|avcodec|cudnn|cublas|nvcuda|mkl_|iomp5)", re.IGNORECASE
)


def runtime_requirements() -> list[Requirement]:
    """The direct runtime dependencies from pyproject.toml."""
    with open(PROJECT_ROOT / "pyproject.toml", "rb") as file:
        return [Requirement(entry) for entry in tomllib.load(file)["project"]["dependencies"]]


def _applies(requirement: Requirement, extras: set[str]) -> bool:
    if requirement.marker is None:
        return True
    return any(requirement.marker.evaluate({"extra": extra}) for extra in extras | {""})


def shipped_packages(requirements: list[Requirement]) -> dict[str, Distribution]:
    """Every installed package the given requirements pull in, by name."""
    packages: dict[str, Distribution] = {}
    visited: set[tuple[str, frozenset[str]]] = set()
    queue = [requirement for requirement in requirements if _applies(requirement, set())]
    while queue:
        requirement = queue.pop()
        name = canonicalize_name(requirement.name)
        key = (name, frozenset(requirement.extras))
        if key in visited:
            continue
        visited.add(key)
        packages[name] = distribution(name)
        children = [Requirement(entry) for entry in packages[name].requires or []]
        queue.extend(child for child in children if _applies(child, set(requirement.extras)))
    return dict(sorted(packages.items()))


def declared_license(package: Distribution) -> str:
    metadata = package.metadata
    if metadata.get("License-Expression"):
        return str(metadata["License-Expression"])
    classifiers = [
        entry.split(" :: ")[-1]
        for entry in metadata.get_all("Classifier") or []
        if entry.startswith("License ::")
    ]
    if classifiers:
        return ", ".join(classifiers)
    first_line = str(metadata.get("License") or "").strip().split("\n")[0]
    return first_line or "see license text"


def license_texts(name: str, package: Distribution) -> list[str]:
    """The license files inside the package plus our own addition from ``licenses/``."""
    files = [
        Path(str(package.locate_file(entry)))
        for entry in package.files or []
        if _LICENSE_FILE_RE.search(entry.name) and entry.suffix not in _CODE_SUFFIXES
    ]
    files.append(EXTRA_TEXTS_DIR / f"{name}.txt")
    texts = [
        path.read_text(encoding="utf-8", errors="replace").strip()
        for path in files
        if path.is_file()
    ]
    return list(dict.fromkeys(text for text in texts if text))


def find_problems(packages: dict[str, Distribution]) -> list[str]:
    problems = []
    for name, package in packages.items():
        declared = declared_license(package)
        if _COPYLEFT_RE.search(declared):
            problems.append(f"{name}: license '{declared}' must not be bundled")
        if not license_texts(name, package):
            problems.append(f"{name}: no license text; add licenses/{name}.txt")
        problems.extend(
            f"{name}: contains {entry.name}, which must not be bundled"
            for entry in package.files or []
            if _BLOCKED_LIBRARY_RE.match(entry.name) and entry.suffix not in _CODE_SUFFIXES
        )
    return problems


def render_notices(packages: dict[str, Distribution]) -> str:
    parts = ["Python packages\n"]
    for name, package in packages.items():
        header = f"{SEPARATOR}\n{name} {package.version}\nLicense: {declared_license(package)}\n"
        parts.append(header + "\n" + "\n\n".join(license_texts(name, package)) + "\n")
    return "\n".join(parts)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", maxsplit=1)[0])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true", help="report license problems")
    action.add_argument("--append", type=Path, metavar="FILE", help="add the texts to FILE")
    args = parser.parse_args()

    packages = shipped_packages(runtime_requirements())
    problems = find_problems(packages)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    if args.append:
        with open(args.append, "a", encoding="utf-8") as file:
            file.write("\n" + render_notices(packages))
    print(f"{len(packages)} Python packages, no license problems.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
