"""Brings an adventure file's manifest up to the current format (``CURRENT_VERSION``).

The importer reads every supported older format on the fly, but the file itself stays old.
``upgrade_manifest`` writes the same result back, so an author can keep their ``.adv`` /
``.adz`` in the current format (``scripts/convert_adventure.py``). Format ``1.6.0`` introduced
the character roster (``legacy_roster.upgrade_legacy_roster``, the conversion the importer and the
database migration use), and ``1.7.0`` adds the declarative ``status_effects`` catalog (defaulting
to ``[]``). Everything else from 1.3.1 on is additive, so it is kept as it is. Older files lack
fields that cannot be made up (crafting recipes, chapters) and are refused.
"""

from __future__ import annotations

import io
import json
import zipfile
from copy import deepcopy
from typing import Any, Optional

from backend.core.adventure_format import (
    CURRENT_VERSION,
    DEPRECATED_BELOW_VERSION,
    FORMAT_NAME,
    is_version_below,
)
from backend.engine.adventures.adventure_import_support import check_adz_limits
from backend.engine.characters.legacy_roster import (
    LEGACY_DEFAULT_PROTAGONIST,
    upgrade_legacy_roster,
)
from backend.engine.characters.presets import find_preset
from backend.engine.characters.storage import protagonist_block
from backend.engine.characters.transfer import LEGACY_HERO_KEYS, export_hero_section
from backend.engine.manifest_apply.roster_apply import incoming_roster
from backend.engine.rules.status_effects import normalize_status_effects

MANIFEST_NAME = "adventure.adv"


class FormatUpgradeError(ValueError):
    """The manifest cannot be brought to the current format."""


def manifest_version(manifest: Any) -> str:
    return str(manifest.get("version") or "").strip() if isinstance(manifest, dict) else ""


def outdated_version(manifest: Any) -> Optional[str]:
    """The manifest's version when it is older than the current format, else ``None``."""
    version = manifest_version(manifest)
    return version if is_version_below(version, CURRENT_VERSION) else None


def import_notice(manifest: Any) -> dict[str, Any]:
    """Response keys for an import: the old version the file was converted from, if any."""
    if isinstance(manifest, dict) and manifest.get("type") == "SESSION_BUNDLE":
        return {}
    version = outdated_version(manifest)
    return {"converted_from": version, "format_version": CURRENT_VERSION} if version else {}


def _check_upgradable(manifest: Any) -> str:
    if not isinstance(manifest, dict):
        raise FormatUpgradeError("The file holds no adventure manifest.")
    if manifest.get("type") == "SESSION_BUNDLE":
        raise FormatUpgradeError("Session bundles are not converted; export the session again.")
    version = manifest_version(manifest)
    if not version:
        raise FormatUpgradeError("The manifest has no version.")
    if is_version_below(version, DEPRECATED_BELOW_VERSION):
        raise FormatUpgradeError(
            f"Format {version} is older than {DEPRECATED_BELOW_VERSION} and cannot be converted "
            "as a file: import it and export it again."
        )
    return version


def _roster(manifest: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The file's characters; an old file without any plays the old stand-in protagonist."""
    roster = incoming_roster(manifest)
    if roster is not None:
        return roster
    return upgrade_legacy_roster(dict(LEGACY_DEFAULT_PROTAGONIST), None, None, None)


def _write_roster(manifest: dict[str, Any]) -> None:
    characters, selection = _roster(manifest)
    block = manifest.get("adventure") if isinstance(manifest.get("adventure"), dict) else manifest
    for key in LEGACY_HERO_KEYS:
        manifest.pop(key, None)
        block.pop(key, None)
    # Portraits stay as the file names them (``assets/`` paths in an .adz).
    block.update(export_hero_section(characters, selection, lambda url: url))
    default = find_preset(characters, block["character_selection"]["default_hero_id"])
    manifest["protagonist"] = protagonist_block(default)


def _write_status_effects(manifest: dict[str, Any]) -> None:
    """Ensures 1.7.0 top-level ``status_effects`` exists without dropping existing definitions."""
    raw = manifest.get("status_effects")
    if raw is None and isinstance(manifest.get("adventure"), dict):
        raw = manifest["adventure"].pop("status_effects", None)
    manifest["status_effects"] = normalize_status_effects(raw)


def upgrade_manifest(manifest: Any) -> dict[str, Any]:
    """A copy of ``manifest`` in the current format (unchanged when it already is)."""
    version = _check_upgradable(manifest)
    result = deepcopy(manifest)
    if not is_version_below(version, CURRENT_VERSION):
        return result
    _write_roster(result)
    _write_status_effects(result)
    result["format"] = FORMAT_NAME
    result["version"] = CURRENT_VERSION
    return result


def _manifest_bytes(manifest: dict[str, Any]) -> bytes:
    return json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")


def read_file_manifest(data: bytes, is_adz: bool) -> dict[str, Any]:
    """The manifest of an ``.adz`` bundle or ``.adv`` file."""
    if not is_adz:
        return json.loads(data.decode("utf-8"))
    with zipfile.ZipFile(io.BytesIO(data)) as bundle:
        if not check_adz_limits(bundle.infolist()) or MANIFEST_NAME not in bundle.namelist():
            raise FormatUpgradeError("The .adz bundle is invalid or has no adventure.adv.")
        return json.loads(bundle.read(MANIFEST_NAME).decode("utf-8"))


def _rebuilt_bundle(data: bytes, manifest: dict[str, Any]) -> bytes:
    """The bundle with the new manifest; every other entry is copied unchanged."""
    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data)) as source,
        zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target,
    ):
        target.writestr(MANIFEST_NAME, _manifest_bytes(manifest))
        for info in source.infolist():
            if info.filename != MANIFEST_NAME:
                target.writestr(info, source.read(info.filename))
    return out.getvalue()


def upgrade_file_bytes(data: bytes, is_adz: bool) -> tuple[bytes, str]:
    """``(converted file, original version)``; the bytes are unchanged when nothing was old."""
    manifest = read_file_manifest(data, is_adz)
    upgraded = upgrade_manifest(manifest)
    version = manifest_version(manifest)
    if not is_version_below(version, CURRENT_VERSION):
        return data, version
    if is_adz:
        return _rebuilt_bundle(data, upgraded), version
    return _manifest_bytes(upgraded), version
