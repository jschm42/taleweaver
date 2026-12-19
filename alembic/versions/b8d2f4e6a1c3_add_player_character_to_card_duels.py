"""add player character columns to card_duels

Revision ID: b8d2f4e6a1c3
Revises: a7c9e1f3b5d7
Create Date: 2026-12-19 10:40:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "b8d2f4e6a1c3"
down_revision: Union[str, Sequence[str], None] = "a7c9e1f3b5d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("card_duels", schema=None) as batch_op:
        batch_op.add_column(sa.Column("player_character_id", sa.String(length=36), nullable=True))
        batch_op.add_column(
            sa.Column("player_name", sa.String(length=120), nullable=False, server_default="You")
        )
        batch_op.add_column(sa.Column("player_portrait", sa.String(length=500), nullable=True))
        batch_op.create_foreign_key(
            "fk_card_duels_player_character_id_user_characters",
            "user_characters",
            ["player_character_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            op.f("ix_card_duels_player_character_id"),
            ["player_character_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("card_duels", schema=None) as batch_op:
        batch_op.drop_index(op.f("ix_card_duels_player_character_id"))
        batch_op.drop_constraint(
            "fk_card_duels_player_character_id_user_characters", type_="foreignkey"
        )
        batch_op.drop_column("player_portrait")
        batch_op.drop_column("player_name")
        batch_op.drop_column("player_character_id")
