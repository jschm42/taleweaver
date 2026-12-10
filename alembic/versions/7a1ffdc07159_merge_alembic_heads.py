"""merge alembic heads

Revision ID: 7a1ffdc07159
Revises: b8d0f2a4c6e8, e8b2c4d6f1a0
Create Date: 2026-12-10 13:07:28.370509
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa



# revision identifiers, used by Alembic.
revision: str = '7a1ffdc07159'
down_revision: Union[str, Sequence[str], None] = ('b8d0f2a4c6e8', 'e8b2c4d6f1a0')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
