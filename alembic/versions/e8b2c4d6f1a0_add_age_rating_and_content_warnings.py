"""add age_rating and content_warnings to adventure_templates

Revision ID: e8b2c4d6f1a0
Revises: d4f6a8c0e2b1
Create Date: 2026-12-10 08:00:00.000000
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e8b2c4d6f1a0"
down_revision = "d4f6a8c0e2b1"
branch_labels = None
depends_on = None


def _columns(table: str) -> set[str]:
    insp = sa.inspect(op.get_bind())
    if table not in insp.get_table_names():
        return set()
    return {column["name"] for column in insp.get_columns(table)}


def upgrade() -> None:
    columns = _columns("adventure_templates")
    if not columns:
        return
    with op.batch_alter_table("adventure_templates", schema=None) as batch_op:
        if "age_rating" not in columns:
            batch_op.add_column(sa.Column("age_rating", sa.Integer(), nullable=True))
        if "content_warnings" not in columns:
            batch_op.add_column(sa.Column("content_warnings", sa.JSON(), nullable=True))


def downgrade() -> None:
    columns = _columns("adventure_templates")
    if not columns:
        return
    with op.batch_alter_table("adventure_templates", schema=None) as batch_op:
        if "content_warnings" in columns:
            batch_op.drop_column("content_warnings")
        if "age_rating" in columns:
            batch_op.drop_column("age_rating")
