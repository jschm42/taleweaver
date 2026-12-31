"""add editor changes (undo of the editor assistant)

Revision ID: a4c6e8f0b2d5
Revises: f2b4d6e8a0c3
Create Date: 2026-12-31 16:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a4c6e8f0b2d5"
down_revision: Union[str, Sequence[str], None] = "f2b4d6e8a0c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # docs/specs/editor_assistant.md, section 7.
    op.create_table(
        "editor_changes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("template_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("changes", sa.JSON(), nullable=False),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["template_id"], ["adventure_templates.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_editor_changes_template_id", "editor_changes", ["template_id"])


def downgrade() -> None:
    op.drop_index("ix_editor_changes_template_id", table_name="editor_changes")
    op.drop_table("editor_changes")
