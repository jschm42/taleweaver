"""add Talewyrd user_cards, user_card_decks, card_duels tables and favorite_deck_id

Revision ID: a7c9e1f3b5d7
Revises: 352158e74d98
Create Date: 2026-12-19 09:35:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "a7c9e1f3b5d7"
down_revision: Union[str, Sequence[str], None] = "352158e74d98"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_cards",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("card_id", sa.String(length=80), nullable=False),
        sa.Column("set_label", sa.String(length=80), nullable=True),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("origin", sa.String(length=20), nullable=False),
        sa.Column("image_style", sa.String(length=200), nullable=True),
        sa.Column("image_url", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "card_id", name="uq_user_cards_user_card"),
    )
    op.create_index(op.f("ix_user_cards_user_id"), "user_cards", ["user_id"], unique=False)
    op.create_index(op.f("ix_user_cards_card_id"), "user_cards", ["card_id"], unique=False)

    op.create_table(
        "user_card_decks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("variant", sa.String(length=20), nullable=False),
        sa.Column("image_style", sa.String(length=200), nullable=True),
        sa.Column("cards", sa.JSON(), nullable=False),
        sa.Column("dice_bag", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_user_card_decks_user_id"), "user_card_decks", ["user_id"], unique=False
    )

    op.create_table(
        "card_duels",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("variant", sa.String(length=20), nullable=False),
        sa.Column("player_deck_id", sa.String(length=64), nullable=True),
        sa.Column("player_deck_name", sa.String(length=120), nullable=False),
        sa.Column("opponent_character_id", sa.String(length=36), nullable=True),
        sa.Column("opponent_name", sa.String(length=120), nullable=False),
        sa.Column("opponent_portrait", sa.String(length=500), nullable=True),
        sa.Column("opponent_deck_id", sa.String(length=64), nullable=True),
        sa.Column("opponent_deck_name", sa.String(length=120), nullable=False),
        sa.Column("opponent_skill", sa.String(length=20), nullable=False),
        sa.Column("opponent_style", sa.String(length=20), nullable=False),
        sa.Column("state_json", sa.JSON(), nullable=False),
        sa.Column("turns_played", sa.Integer(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["opponent_character_id"], ["user_characters.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_card_duels_user_id"), "card_duels", ["user_id"], unique=False)
    op.create_index(op.f("ix_card_duels_status"), "card_duels", ["status"], unique=False)
    op.create_index(
        op.f("ix_card_duels_opponent_character_id"),
        "card_duels",
        ["opponent_character_id"],
        unique=False,
    )

    with op.batch_alter_table("user_characters", schema=None) as batch_op:
        batch_op.add_column(sa.Column("favorite_deck_id", sa.String(length=64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("user_characters", schema=None) as batch_op:
        batch_op.drop_column("favorite_deck_id")

    op.drop_index(op.f("ix_card_duels_opponent_character_id"), table_name="card_duels")
    op.drop_index(op.f("ix_card_duels_status"), table_name="card_duels")
    op.drop_index(op.f("ix_card_duels_user_id"), table_name="card_duels")
    op.drop_table("card_duels")

    op.drop_index(op.f("ix_user_card_decks_user_id"), table_name="user_card_decks")
    op.drop_table("user_card_decks")

    op.drop_index(op.f("ix_user_cards_card_id"), table_name="user_cards")
    op.drop_index(op.f("ix_user_cards_user_id"), table_name="user_cards")
    op.drop_table("user_cards")
