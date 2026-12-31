"""add banner_text to adventure_templates

Revision ID: e1a3c5d7f9b2
Revises: d0f2b4c6e8a1
Create Date: 2026-12-31 08:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e1a3c5d7f9b2"
down_revision: Union[str, Sequence[str], None] = "d0f2b4c6e8a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.add_column(sa.Column("banner_text", sa.String(length=20), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.drop_column("banner_text")
