"""add the character library (user_characters), retire the legacy characters table

Players keep hero sheets in a library of their own (docs/specs/selectable_protagonists.md,
section 6). The legacy ``characters`` table had no frontend and no API user; it is dropped
only when it holds no rows, so no data is lost.

Revision ID: a7c9e1b3d5f7
Revises: f3b5d7e9a1c2
Create Date: 2026-12-04 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7c9e1b3d5f7"
down_revision: Union[str, Sequence[str], None] = "f3b5d7e9a1c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _legacy_table_is_empty() -> bool:
    bind = op.get_bind()
    if "characters" not in sa.inspect(bind).get_table_names():
        return False
    return not bind.execute(sa.text("SELECT 1 FROM characters LIMIT 1")).first()


def _create_user_characters() -> None:
    op.create_table(
        "user_characters",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("sheet", sa.JSON(), nullable=False),
        sa.Column("image_style", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_user_characters_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_characters"),
    )


def upgrade() -> None:
    # SQLite runs this DDL outside a transaction: an interrupted earlier run may have left the
    # table or the index behind without stamping the revision, so only missing parts are made.
    inspector = sa.inspect(op.get_bind())
    if "user_characters" not in inspector.get_table_names():
        _create_user_characters()
        inspector = sa.inspect(op.get_bind())
    indexes = {index["name"] for index in inspector.get_indexes("user_characters")}
    if "ix_user_characters_user_id" not in indexes:
        op.create_index("ix_user_characters_user_id", "user_characters", ["user_id"])
    if _legacy_table_is_empty():
        op.drop_table("characters")


def downgrade() -> None:
    op.drop_index("ix_user_characters_user_id", table_name="user_characters")
    op.drop_table("user_characters")
    if "characters" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "characters",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=30), nullable=False),
        sa.Column("profile_image", sa.String(length=255), nullable=True),
        sa.Column("stats", sa.JSON(), nullable=False),
        sa.Column("strength", sa.Integer(), nullable=False),
        sa.Column("intelligence", sa.Integer(), nullable=False),
        sa.Column("wisdom", sa.Integer(), nullable=False),
        sa.Column("dexterity", sa.Integer(), nullable=False),
        sa.Column("charisma", sa.Integer(), nullable=False),
        sa.Column("armor_class", sa.Integer(), nullable=False),
        sa.Column("inventory", sa.JSON(), nullable=False),
        sa.Column("equipment", sa.JSON(), nullable=False),
        sa.Column("status_effects", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
