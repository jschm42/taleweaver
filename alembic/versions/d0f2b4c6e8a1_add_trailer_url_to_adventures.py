"""add trailer_url to adventure_templates

Revision ID: d0f2b4c6e8a1
Revises: c9e1a3b5d7f0
Create Date: 2026-12-30 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d0f2b4c6e8a1"
down_revision: Union[str, Sequence[str], None] = "c9e1a3b5d7f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.add_column(sa.Column("trailer_url", sa.String(length=500), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.drop_column("trailer_url")
