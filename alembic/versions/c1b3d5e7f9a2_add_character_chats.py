"""add character chats and character chat messages

Revision ID: c1b3d5e7f9a2
Revises: a4c6e8f0b2d5
Create Date: 2027-01-01 19:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c1b3d5e7f9a2"
down_revision: Union[str, Sequence[str], None] = "c6e8a0b2d4f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "character_chats",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("situation", sa.Text(), nullable=False),
        sa.Column("ui_skin", sa.String(length=32), nullable=False),
        sa.Column("members", sa.JSON(), nullable=False),
        sa.Column("player_character_id", sa.String(length=36), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("summary_until_message_id", sa.String(length=36), nullable=True),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_character_chats_user_id", "character_chats", ["user_id"])
    op.create_index(
        "ix_character_chats_user_id_last_activity",
        "character_chats",
        ["user_id", "last_activity_at"],
    )

    op.create_table(
        "character_chat_messages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("chat_id", sa.String(length=36), nullable=False),
        sa.Column("sender", sa.String(length=20), nullable=False),
        sa.Column("speaker_id", sa.String(length=36), nullable=True),
        sa.Column("speaker_name", sa.String(length=120), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["chat_id"], ["character_chats.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_character_chat_messages_chat_id",
        "character_chat_messages",
        ["chat_id"],
    )
    op.create_index(
        "ix_character_chat_messages_chat_id_created_at",
        "character_chat_messages",
        ["chat_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_character_chat_messages_chat_id_created_at",
        table_name="character_chat_messages",
    )
    op.drop_index(
        "ix_character_chat_messages_chat_id",
        table_name="character_chat_messages",
    )
    op.drop_table("character_chat_messages")
    op.drop_index(
        "ix_character_chats_user_id_last_activity",
        table_name="character_chats",
    )
    op.drop_index("ix_character_chats_user_id", table_name="character_chats")
    op.drop_table("character_chats")
