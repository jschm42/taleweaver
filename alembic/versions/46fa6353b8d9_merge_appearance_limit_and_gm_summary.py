"""merge appearance limit and gm summary

Revision ID: 46fa6353b8d9
Revises: 7c2d9e4f1b3a, 9c4d2e7a1b35
Create Date: 2026-12-16 08:38:38.614349
"""

from typing import Sequence, Union

# revision identifiers, used by Alembic.
revision: str = "46fa6353b8d9"
down_revision: Union[str, Sequence[str], None] = ("7c2d9e4f1b3a", "9c4d2e7a1b35")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
