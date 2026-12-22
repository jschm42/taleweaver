"""Default version and license metadata for newly generated adventures."""

from datetime import UTC, datetime
from typing import Optional

from backend.core.content_credits import ContentCredits

DEFAULT_VERSION = "1.0.0"
DEFAULT_LICENSE = "CC BY-NC 4.0"
DEFAULT_LICENSE_URL = "https://creativecommons.org/licenses/by-nc/4.0/"


def default_license_fields(
    username: str,
    version: Optional[str] = None,
    creator: Optional[str] = None,
    copyright: Optional[str] = None,
    license: Optional[str] = None,
    license_url: Optional[str] = None,
    credits: Optional[ContentCredits] = None,
) -> dict[str, str]:
    """Returns template metadata, filling every missing value with a default.

    The player's own defaults (``credits``) come before the built-in ones. A license URL is only
    filled in together with its license, so it never points to a different one.
    """
    own = credits or ContentCredits()
    if not license and own.license:
        license, license_url = own.license, license_url or own.license_url
    elif not license:
        license_url = license_url or DEFAULT_LICENSE_URL
    year = datetime.now(UTC).year
    return {
        "version": version or DEFAULT_VERSION,
        "creator": creator or username,
        "copyright": copyright or own.copyright or f"Copyright (c) {year} by {username}",
        "license": license or DEFAULT_LICENSE,
        "license_url": license_url or "",
    }
