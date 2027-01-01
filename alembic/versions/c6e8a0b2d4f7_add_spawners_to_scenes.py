"""add spawners to scenes

Revision ID: c6e8a0b2d4f7
Revises: a4c6e8f0b2d5
Create Date: 2027-01-01 20:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c6e8a0b2d4f7"
down_revision: Union[str, Sequence[str], None] = "a4c6e8f0b2d5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # docs/specs/npc_pool.md; NULL = the scene has no spawners.
    with op.batch_alter_table("world_scenes") as batch_op:
        batch_op.add_column(sa.Column("spawners", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("world_scenes") as batch_op:
        batch_op.drop_column("spawners")
