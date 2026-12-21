"""add released_version and released_hash to user_cards and user_card_decks

Revision ID: f6b8d0a2c4e7
Revises: d4a6c8e0f2b5
Create Date: 2026-12-21 16:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "f6b8d0a2c4e7"
down_revision: Union[str, Sequence[str], None] = "d4a6c8e0f2b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = ("user_cards", "user_card_decks")


def upgrade() -> None:
    for table in _TABLES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.add_column(sa.Column("released_version", sa.String(length=32), nullable=True))
            batch_op.add_column(sa.Column("released_hash", sa.String(length=64), nullable=True))


def downgrade() -> None:
    for table in _TABLES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_column("released_hash")
            batch_op.drop_column("released_version")
