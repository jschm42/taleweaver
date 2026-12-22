"""add card_library_settings to server_settings (card sources)

Revision ID: e3a5c7d9f1b4
Revises: d2f4b6c8e0a3
Create Date: 2026-12-19 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "e3a5c7d9f1b4"
down_revision: Union[str, Sequence[str], None] = "d2f4b6c8e0a3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("server_settings", schema=None) as batch_op:
        batch_op.add_column(sa.Column("card_library_settings", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("server_settings", schema=None) as batch_op:
        batch_op.drop_column("card_library_settings")
