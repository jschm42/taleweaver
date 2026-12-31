"""add authored dice checks to scenes and exits

Revision ID: f2b4d6e8a0c3
Revises: e1a3c5d7f9b2
Create Date: 2026-12-31 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f2b4d6e8a0c3"
down_revision: Union[str, Sequence[str], None] = "e1a3c5d7f9b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # docs/specs/dice_checks.md, section 5; NULL = no checks.
    for table in ("world_scenes", "world_exits"):
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.add_column(sa.Column("checks", sa.JSON(), nullable=True))


def downgrade() -> None:
    for table in ("world_scenes", "world_exits"):
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_column("checks")
