"""adventure gm summary

Adds ``adventure_templates.gm_summary`` (the story text condensed for the Game Master's prompt)
and ``adventure_templates.use_gm_summary`` (author switch; on by default, off = the GM gets the
full story text). Adventures without a summary keep using the full text.

Revision ID: 9c4d2e7a1b35
Revises: 3e7f1a961892
Create Date: 2026-12-15 10:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "9c4d2e7a1b35"
down_revision: Union[str, Sequence[str], None] = "3e7f1a961892"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.add_column(sa.Column("gm_summary", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("use_gm_summary", sa.Boolean(), nullable=False, server_default=sa.text("1"))
        )


def downgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.drop_column("use_gm_summary")
        batch_op.drop_column("gm_summary")
