"""adventure generation request

Adds ``adventure_templates.generation_request``: the settings an adventure was requested with, kept
until its generation succeeds, so a failed one can be edited and tried again.

Revision ID: e4b9a7d2c5f3
Revises: d3a8f6c1e2b4
Create Date: 2026-12-17 12:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "e4b9a7d2c5f3"
down_revision: Union[str, Sequence[str], None] = "d3a8f6c1e2b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.add_column(sa.Column("generation_request", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.drop_column("generation_request")
