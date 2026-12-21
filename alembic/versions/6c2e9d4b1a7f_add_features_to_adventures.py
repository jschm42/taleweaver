"""add features to adventures

Feature module switches (``{feature_id: "on" | "off"}``); NULL keeps every feature on auto,
so existing adventures behave as before.

Revision ID: 6c2e9d4b1a7f
Revises: 352158e74d98
Create Date: 2026-12-19 22:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6c2e9d4b1a7f"
down_revision: Union[str, Sequence[str], None] = "352158e74d98"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("adventure_templates", schema=None) as batch_op:
        batch_op.add_column(sa.Column("features", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("adventure_templates", schema=None) as batch_op:
        batch_op.drop_column("features")
