"""adventure premise replaces the GM summary

Adds ``adventure_templates.premise`` (the short setting frame the Game Master gets instead of the
whole plot) and drops ``gm_summary`` / ``use_gm_summary``: the GM summary was condensed from the
story text, which is informational only and never reaches the Game Master
(docs/specs/gm_context.md). Summaries are not carried over, because they deliberately kept every
twist of the whole story; adventures without a premise fall back to their plot until the author
writes one.

Revision ID: d3a8f6c1e2b4
Revises: 46fa6353b8d9
Create Date: 2026-12-16 12:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "d3a8f6c1e2b4"
down_revision: Union[str, Sequence[str], None] = "46fa6353b8d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.add_column(sa.Column("premise", sa.Text(), nullable=True))
        batch_op.drop_column("use_gm_summary")
        batch_op.drop_column("gm_summary")


def downgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.add_column(sa.Column("gm_summary", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("use_gm_summary", sa.Boolean(), nullable=False, server_default=sa.text("1"))
        )
        batch_op.drop_column("premise")
