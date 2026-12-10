"""add the player's own music (user_music_tracks, user_music_profiles)

Players keep direct audio URLs and profiles that map game situations to playlists
(docs/specs/player_music.md).

Revision ID: b8d0f2a4c6e8
Revises: d4f6a8c0e2b1
Create Date: 2026-12-10 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b8d0f2a4c6e8"
down_revision: Union[str, Sequence[str], None] = "d4f6a8c0e2b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def _owner(table: str) -> list:
    return [
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=f"fk_{table}_user_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=f"pk_{table}"),
    ]


def _create_tracks() -> None:
    op.create_table(
        "user_music_tracks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("artist", sa.String(length=120), nullable=True),
        sa.Column("url", sa.String(length=2000), nullable=True),
        *_timestamps(),
        *_owner("user_music_tracks"),
    )


def _create_profiles() -> None:
    op.create_table(
        "user_music_profiles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("situations", sa.JSON(), nullable=False),
        sa.Column("shuffle", sa.Boolean(), nullable=False),
        *_timestamps(),
        *_owner("user_music_profiles"),
    )


def _ensure_index(table: str) -> None:
    index = f"ix_{table}_user_id"
    existing = {item["name"] for item in sa.inspect(op.get_bind()).get_indexes(table)}
    if index not in existing:
        op.create_index(index, table, ["user_id"])


def upgrade() -> None:
    # SQLite runs this DDL outside a transaction: only missing parts are made, so an
    # interrupted earlier run can be repeated.
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "user_music_tracks" not in tables:
        _create_tracks()
    if "user_music_profiles" not in tables:
        _create_profiles()
    _ensure_index("user_music_tracks")
    _ensure_index("user_music_profiles")


def downgrade() -> None:
    op.drop_index("ix_user_music_profiles_user_id", table_name="user_music_profiles")
    op.drop_table("user_music_profiles")
    op.drop_index("ix_user_music_tracks_user_id", table_name="user_music_tracks")
    op.drop_table("user_music_tracks")
