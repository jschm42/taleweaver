"""raise appearance keyword limit to 300 characters

Revision ID: 7c2d9e4f1b3a
Revises: 3e7f1a961892
Create Date: 2026-12-15 12:00:00.000000
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7c2d9e4f1b3a"
down_revision = "3e7f1a961892"
branch_labels = None
depends_on = None

_COLUMNS = (
    ("avatars", "appearance"),
    ("world_entities", "appearance"),
    ("adventure_templates", "cover_appearance"),
)


def _resize(old_length: int, new_length: int) -> None:
    for table, column in _COLUMNS:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.alter_column(
                column,
                existing_type=sa.String(length=old_length),
                type_=sa.String(length=new_length),
                existing_nullable=True,
            )


def upgrade() -> None:
    _resize(100, 300)


def downgrade() -> None:
    _resize(300, 100)
