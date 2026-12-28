"""add access rules (opening hours, NPC present) to exits

Revision ID: a7c9e1b3d5f8
Revises: f6b8d0a2c4e7
Create Date: 2026-12-25 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7c9e1b3d5f8"
down_revision: Union[str, Sequence[str], None] = "f6b8d0a2c4e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # docs/specs/exit_opening_hours.md; NULL = always open.
    with op.batch_alter_table("world_exits", schema=None) as batch_op:
        batch_op.add_column(sa.Column("access", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("world_exits", schema=None) as batch_op:
        batch_op.drop_column("access")
