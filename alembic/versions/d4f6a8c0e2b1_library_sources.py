"""add library_settings to server_settings (adventure library sources)

Revision ID: d4f6a8c0e2b1
Revises: c8c58616786e
Create Date: 2026-12-09 10:00:00.000000
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4f6a8c0e2b1"
down_revision = "c8c58616786e"
branch_labels = None
depends_on = None


def _columns(table: str) -> set[str]:
    insp = sa.inspect(op.get_bind())
    if table not in insp.get_table_names():
        return set()
    return {column["name"] for column in insp.get_columns(table)}


def upgrade() -> None:
    columns = _columns("server_settings")
    if columns and "library_settings" not in columns:
        with op.batch_alter_table("server_settings", schema=None) as batch_op:
            batch_op.add_column(sa.Column("library_settings", sa.JSON(), nullable=True))


def downgrade() -> None:
    if "library_settings" in _columns("server_settings"):
        with op.batch_alter_table("server_settings", schema=None) as batch_op:
            batch_op.drop_column("library_settings")
