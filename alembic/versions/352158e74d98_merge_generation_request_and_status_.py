"""merge generation request and status effects

Revision ID: 352158e74d98
Revises: e4b9a7d2c5f3, 9f3c1e7b2d4a
Create Date: 2026-12-17 17:35:17.255367
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa



# revision identifiers, used by Alembic.
revision: str = '352158e74d98'
down_revision: Union[str, Sequence[str], None] = ('e4b9a7d2c5f3', '9f3c1e7b2d4a')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
