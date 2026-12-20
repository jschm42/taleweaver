"""music playlists, uploads, provider links and promoted playlists

Adds ``user_music_playlists`` (name, description, link, ordered tracks, shuffle; promoted
playlists have no ``user_id``) and the track columns for uploads (``file_name``, ``file_size``),
provider song pages (``source_url``) and promoted tracks (``promoted_key``, ``user_id`` now
nullable). Profiles now map each situation to one playlist: every non-empty situation list of
an existing profile becomes a playlist "<profile> - <situation>" with the profile's shuffle
setting, and the profile's ``shuffle`` column goes away (docs/specs/player_music.md).

Revision ID: c3e5a7b9d1f2
Revises: 6c2e9d4b1a7f
Create Date: 2026-12-20 12:00:00.000000

"""

import json
from datetime import UTC, datetime
from typing import Any, Sequence, Union

import sqlalchemy as sa
import uuid6

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3e5a7b9d1f2"
down_revision: Union[str, Sequence[str], None] = "6c2e9d4b1a7f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SITUATION_LABELS = {"explore": "Exploring", "combat": "Combat"}


def _create_playlists() -> None:
    op.create_table(
        "user_music_playlists",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("link_url", sa.String(length=2000), nullable=True),
        sa.Column("track_ids", sa.JSON(), nullable=False),
        sa.Column("shuffle", sa.Boolean(), nullable=False),
        sa.Column("promoted_key", sa.String(length=80), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_user_music_playlists_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_music_playlists"),
        sa.UniqueConstraint("promoted_key", name="uq_user_music_playlists_promoted_key"),
    )
    op.create_index("ix_user_music_playlists_user_id", "user_music_playlists", ["user_id"])


def _extend_tracks() -> None:
    with op.batch_alter_table("user_music_tracks") as batch:
        batch.alter_column("user_id", existing_type=sa.String(length=36), nullable=True)
        batch.add_column(sa.Column("source_url", sa.String(length=2000), nullable=True))
        batch.add_column(sa.Column("file_name", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("file_size", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("promoted_key", sa.String(length=160), nullable=True))
    op.create_index("ix_user_music_tracks_promoted_key", "user_music_tracks", ["promoted_key"])


def _situations(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {}
    return raw if isinstance(raw, dict) else {}


def _profiles_to_playlists() -> None:
    """Every situation track list of a profile becomes a playlist the situation names."""
    bind = op.get_bind()
    playlists = sa.table(
        "user_music_playlists",
        sa.column("id", sa.String),
        sa.column("user_id", sa.String),
        sa.column("name", sa.String),
        sa.column("track_ids", sa.JSON),
        sa.column("shuffle", sa.Boolean),
        sa.column("position", sa.Integer),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    profiles = sa.table(
        "user_music_profiles",
        sa.column("id", sa.String),
        sa.column("situations", sa.JSON),
    )
    rows = bind.execute(
        sa.text("SELECT id, user_id, name, situations, shuffle FROM user_music_profiles")
    ).fetchall()
    now = datetime.now(UTC)
    for profile_id, user_id, name, raw, shuffle in rows:
        mapped: dict[str, str] = {}
        for situation, track_ids in _situations(raw).items():
            if situation not in _SITUATION_LABELS or not isinstance(track_ids, list):
                continue
            if not track_ids:
                continue
            playlist_id = str(uuid6.uuid7())
            label = f"{name} - {_SITUATION_LABELS[situation]}"[:80]
            bind.execute(
                playlists.insert().values(
                    id=playlist_id,
                    user_id=user_id,
                    name=label,
                    track_ids=[str(t) for t in track_ids],
                    shuffle=bool(shuffle),
                    position=0,
                    created_at=now,
                    updated_at=now,
                )
            )
            mapped[situation] = playlist_id
        bind.execute(profiles.update().where(profiles.c.id == profile_id).values(situations=mapped))


def upgrade() -> None:
    _create_playlists()
    _extend_tracks()
    _profiles_to_playlists()
    with op.batch_alter_table("user_music_profiles") as batch:
        batch.drop_column("shuffle")


def downgrade() -> None:
    with op.batch_alter_table("user_music_profiles") as batch:
        batch.add_column(
            sa.Column("shuffle", sa.Boolean(), nullable=False, server_default=sa.true())
        )
    op.execute("UPDATE user_music_profiles SET situations = '{}'")
    op.execute("DELETE FROM user_music_tracks WHERE user_id IS NULL")
    op.drop_index("ix_user_music_tracks_promoted_key", table_name="user_music_tracks")
    with op.batch_alter_table("user_music_tracks") as batch:
        batch.drop_column("promoted_key")
        batch.drop_column("file_size")
        batch.drop_column("file_name")
        batch.drop_column("source_url")
        batch.alter_column("user_id", existing_type=sa.String(length=36), nullable=False)
    op.drop_index("ix_user_music_playlists_user_id", table_name="user_music_playlists")
    op.drop_table("user_music_playlists")
