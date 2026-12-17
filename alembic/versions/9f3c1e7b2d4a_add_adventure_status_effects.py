"""add adventure status effects

Adds ``adventure_templates.status_effects``: JSON list of declarative status effect
definitions introduced in manifest format 1.7.0.

Revision ID: 9f3c1e7b2d4a
Revises: 3e7f1a961892
Create Date: 2026-12-16 15:10:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "9f3c1e7b2d4a"
down_revision: Union[str, Sequence[str], None] = "3e7f1a961892"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.add_column(sa.Column("status_effects", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.drop_column("status_effects")
