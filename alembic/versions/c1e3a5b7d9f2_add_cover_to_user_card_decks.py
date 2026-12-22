"""add cover columns to user_card_decks

Revision ID: c1e3a5b7d9f2
Revises: b8d2f4e6a1c3
Create Date: 2026-12-19 12:20:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "c1e3a5b7d9f2"
down_revision: Union[str, Sequence[str], None] = "b8d2f4e6a1c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("user_card_decks", schema=None) as batch_op:
        batch_op.add_column(sa.Column("cover_card_id", sa.String(length=80), nullable=True))
        batch_op.add_column(sa.Column("cover_image_url", sa.String(length=500), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("user_card_decks", schema=None) as batch_op:
        batch_op.drop_column("cover_image_url")
        batch_op.drop_column("cover_card_id")
