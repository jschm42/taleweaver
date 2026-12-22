"""merge talewyrd and music playlists heads

Revision ID: b9d1f3a5c7e8
Revises: a6c8e0b2d4f7, e7a9c1d3f5b8
Create Date: 2026-12-21 10:00:00.000000

"""

from typing import Sequence, Union

# revision identifiers, used by Alembic.
revision: str = "b9d1f3a5c7e8"
down_revision: Union[str, Sequence[str], None] = ("a6c8e0b2d4f7", "e7a9c1d3f5b8")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Both branches are already applied; nothing else to change."""


def downgrade() -> None:
    """The merge itself changed nothing."""
