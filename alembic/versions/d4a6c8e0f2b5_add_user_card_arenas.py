"""add user_card_arenas and card_duels.arena_id

Revision ID: d4a6c8e0f2b5
Revises: b9d1f3a5c7e8
Create Date: 2026-12-21 11:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "d4a6c8e0f2b5"
down_revision: Union[str, Sequence[str], None] = "b9d1f3a5c7e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_card_arenas",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("style", sa.String(length=32), nullable=False),
        sa.Column("image_url", sa.String(length=500), nullable=True),
        sa.Column("image_prompt", sa.Text(), nullable=True),
        sa.Column("music_kind", sa.String(length=16), nullable=True),
        sa.Column("music_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_user_card_arenas_user_id"), "user_card_arenas", ["user_id"], unique=False
    )
    with op.batch_alter_table("card_duels", schema=None) as batch_op:
        batch_op.add_column(sa.Column("arena_id", sa.String(length=36), nullable=True))
        batch_op.create_index(batch_op.f("ix_card_duels_arena_id"), ["arena_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_card_duels_arena_id_user_card_arenas",
            "user_card_arenas",
            ["arena_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("card_duels", schema=None) as batch_op:
        batch_op.drop_constraint("fk_card_duels_arena_id_user_card_arenas", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_card_duels_arena_id"))
        batch_op.drop_column("arena_id")

    op.drop_index(op.f("ix_user_card_arenas_user_id"), table_name="user_card_arenas")
    op.drop_table("user_card_arenas")
