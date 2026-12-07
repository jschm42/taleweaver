"""Merge the OAuth/OIDC and the character roster migration heads.

Both branches started from ``e8c9d1a2b3f4`` and reached ``main`` separately, which left two heads;
``alembic upgrade head`` (Docker entrypoint, setup scripts) refuses to run with two heads.
No schema change.

Revision ID: c8c58616786e
Revises: a8c1d2e3f4b5, c2e4a6b8d0f1
Create Date: 2026-12-07 19:22:19.633528
"""

from typing import Sequence, Union

# revision identifiers, used by Alembic.
revision: str = "c8c58616786e"
down_revision: Union[str, Sequence[str], None] = ("a8c1d2e3f4b5", "c2e4a6b8d0f1")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Nothing to change: this revision only joins the two heads."""


def downgrade() -> None:
    """Nothing to change: this revision only joins the two heads."""
