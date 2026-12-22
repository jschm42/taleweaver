"""Checks for the paths a remote index lists (CWE-22)."""

from __future__ import annotations

SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
ASSETS_DIR = "assets"

# Characters that would change the meaning of a URL path segment or a zip member name.
_FORBIDDEN_PATH_CHARS = frozenset("\\:?#%")


def is_package_path(path: str, manifest_name: str) -> bool:
    """True for ``manifest_name`` and plain relative paths below ``assets/``.

    The index is remote data, so every listed path is checked before it is turned into
    a URL or a zip member name: no absolute paths, no ``..``, no backslashes, and nothing
    outside the two locations a bundle may contain.
    """
    if not path or any(char in _FORBIDDEN_PATH_CHARS for char in path):
        return False
    # Split by hand: PurePosixPath would silently drop "." and empty segments.
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return False
    return path == manifest_name or (len(parts) > 1 and parts[0] == ASSETS_DIR)
