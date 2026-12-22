"""Drop the dice bag of decks: the dice belong to the duel and are the same for both sides

Revision ID: a6c8e0b2d4f7
Revises: e3a5c7d9f1b4
Create Date: 2026-12-19 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "a6c8e0b2d4f7"
down_revision: Union[str, Sequence[str], None] = "e3a5c7d9f1b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("user_card_decks") as batch_op:
        batch_op.drop_column("dice_bag")


def downgrade() -> None:
    # An empty bag was read as the default dice.
    with op.batch_alter_table("user_card_decks") as batch_op:
        batch_op.add_column(sa.Column("dice_bag", sa.JSON(), nullable=False, server_default="[]"))
