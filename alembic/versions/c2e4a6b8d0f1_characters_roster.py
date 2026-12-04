"""characters instead of a template protagonist: store every adventure's characters as a roster

Before, an adventure had a template protagonist (its oldest ``avatars`` row, else the manifest's
``protagonist`` block) with the starting kit, item-free hero presets sharing that kit and
``starting_kit_extras`` for heroes with a tag. Now every character is a full sheet in
``character_presets`` with its own items (docs/specs/selectable_protagonists.md).

Each adventure not yet marked ``character_selection.roster_version`` 2 is converted with
``legacy_roster.upgrade_legacy_roster`` (the protagonist becomes character ``HERO``, presets
without items get its kit, kit extras are folded in by tag), ``starting_kit_extras`` is
cleared, ``original_manifest`` mirrors the roster, and the template avatar row is deleted
unless a session still points at it. Marked adventures are skipped, so an interrupted run
resumes where it stopped.

Downgrade keeps the characters: older code reads ``protagonist`` from the manifest mirror.

Revision ID: c2e4a6b8d0f1
Revises: a7c9e1b3d5f7
Create Date: 2026-12-04 16:00:00.000000

"""

import json
from types import SimpleNamespace
from typing import Any, Optional, Sequence, Union

import sqlalchemy as sa

from alembic import op
from backend.engine.characters.legacy_roster import (
    LEGACY_DEFAULT_PROTAGONIST,
    avatar_values,
    upgrade_legacy_roster,
)
from backend.engine.characters.presets import is_roster
from backend.engine.characters.storage import mirrored_manifest

# revision identifiers, used by Alembic.
revision: str = "c2e4a6b8d0f1"
down_revision: Union[str, Sequence[str], None] = "a7c9e1b3d5f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TEMPLATES = sa.text(
    "SELECT id, character_presets, character_selection, starting_kit_extras, original_manifest "
    "FROM adventure_templates"
)
_TEMPLATE_AVATAR = sa.text(
    "SELECT * FROM avatars WHERE template_id = :tid ORDER BY created_at ASC, id ASC LIMIT 1"
)
_IN_USE = sa.text(
    "SELECT 1 FROM game_sessions WHERE avatar_id = :aid "
    "UNION SELECT 1 FROM session_states WHERE avatar_id = :aid LIMIT 1"
)
_UPDATE = sa.text(
    "UPDATE adventure_templates SET character_presets = :presets, "
    "character_selection = :selection, starting_kit_extras = NULL, "
    "original_manifest = :manifest WHERE id = :tid"
)


def _load(raw: Any) -> Any:
    if isinstance(raw, (str, bytes)):
        try:
            return json.loads(raw)
        except ValueError:
            return None
    return raw


def _avatar(bind: Any, template_id: str) -> Optional[SimpleNamespace]:
    row = bind.execute(_TEMPLATE_AVATAR, {"tid": template_id}).mappings().first()
    if row is None:
        return None
    values = {key: _load(value) if key in ("stats", "inventory", "equipment") else value
              for key, value in row.items()}  # fmt: skip
    return SimpleNamespace(**values)


def _protagonist(manifest: Any, avatar: Optional[SimpleNamespace]) -> dict[str, Any]:
    if avatar is not None:
        return avatar_values(avatar)
    prot = manifest.get("protagonist") if isinstance(manifest, dict) else None
    return prot if isinstance(prot, dict) and prot else dict(LEGACY_DEFAULT_PROTAGONIST)


def _convert(bind: Any, row: Any) -> None:
    manifest = _load(row.original_manifest)
    avatar = _avatar(bind, row.id)
    characters, selection = upgrade_legacy_roster(
        _protagonist(manifest, avatar),
        _load(row.character_presets),
        _load(row.character_selection),
        _load(row.starting_kit_extras),
    )
    section = {"character_presets": characters, "character_selection": selection}
    if isinstance(manifest, dict):
        manifest = mirrored_manifest(manifest, section)
    bind.execute(
        _UPDATE,
        {
            "tid": row.id,
            "presets": json.dumps(characters) if characters else None,
            "selection": json.dumps(selection),
            "manifest": json.dumps(manifest) if manifest is not None else None,
        },
    )
    if avatar is not None and not bind.execute(_IN_USE, {"aid": avatar.id}).first():
        bind.execute(sa.text("DELETE FROM avatars WHERE id = :aid"), {"aid": avatar.id})


def upgrade() -> None:
    bind = op.get_bind()
    for row in bind.execute(_TEMPLATES).fetchall():
        if not is_roster(_load(row.character_selection)):
            _convert(bind, row)


def downgrade() -> None:
    """Nothing to undo: the manifest's ``protagonist`` mirror serves the older code."""
