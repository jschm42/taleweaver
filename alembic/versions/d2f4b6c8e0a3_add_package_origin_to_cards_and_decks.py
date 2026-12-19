"""add package origin columns to user_cards and user_card_decks

Revision ID: d2f4b6c8e0a3
Revises: c1e3a5b7d9f2
Create Date: 2026-12-19 14:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "d2f4b6c8e0a3"
down_revision: Union[str, Sequence[str], None] = "c1e3a5b7d9f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = ("user_cards", "user_card_decks")


def upgrade() -> None:
    for table in _TABLES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.add_column(sa.Column("origin_id", sa.String(length=36), nullable=True))
            batch_op.add_column(sa.Column("source_release", sa.String(length=32), nullable=True))
            batch_op.add_column(sa.Column("source_hash", sa.String(length=64), nullable=True))
            batch_op.create_index(op.f(f"ix_{table}_origin_id"), ["origin_id"], unique=False)
    with op.batch_alter_table("user_card_decks", schema=None) as batch_op:
        batch_op.add_column(sa.Column("credits", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("user_card_decks", schema=None) as batch_op:
        batch_op.drop_column("credits")
    for table in _TABLES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_index(op.f(f"ix_{table}_origin_id"))
            batch_op.drop_column("source_hash")
            batch_op.drop_column("source_release")
            batch_op.drop_column("origin_id")
