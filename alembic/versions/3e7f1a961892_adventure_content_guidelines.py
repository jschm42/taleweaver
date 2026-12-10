"""adventure content guidelines

Adds ``adventure_templates.content_guidelines``: the author's own content rules that every
LLM text for the player follows, next to the age rating.

Revision ID: 3e7f1a961892
Revises: 7a1ffdc07159
Create Date: 2026-12-10 16:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "3e7f1a961892"
down_revision: Union[str, Sequence[str], None] = "7a1ffdc07159"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.add_column(sa.Column("content_guidelines", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("adventure_templates") as batch_op:
        batch_op.drop_column("content_guidelines")
