"""remove provider song links (Suno) from the player's music

Suno no longer serves its audio files to other sites, so these tracks cannot play. Deletes the
tracks whose kind is neither "url" nor "upload" and drops ``user_music_tracks.source_url``.
Playlists drop unknown track ids when they are read (docs/specs/player_music.md).

Revision ID: e7a9c1d3f5b8
Revises: c3e5a7b9d1f2
Create Date: 2026-12-20 20:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e7a9c1d3f5b8"
down_revision: Union[str, Sequence[str], None] = "c3e5a7b9d1f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DELETE FROM user_music_tracks WHERE kind NOT IN ('url', 'upload')")
    with op.batch_alter_table("user_music_tracks") as batch:
        batch.drop_column("source_url")


def downgrade() -> None:
    with op.batch_alter_table("user_music_tracks") as batch:
        batch.add_column(sa.Column("source_url", sa.String(length=2000), nullable=True))
