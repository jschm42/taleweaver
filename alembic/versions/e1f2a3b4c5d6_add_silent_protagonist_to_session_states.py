"""Add the player's silent protagonist option to session states.

Revision ID: e1f2a3b4c5d6
Revises: c8c58616786e
Create Date: 2026-12-09 10:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e1f2a3b4c5d6"
down_revision: Union[str, Sequence[str], None] = "c8c58616786e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add ``session_states.silent_protagonist`` (off for existing sessions)."""
    with op.batch_alter_table("session_states") as batch_op:
        batch_op.add_column(
            sa.Column(
                "silent_protagonist",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )


def downgrade() -> None:
    """Drop ``session_states.silent_protagonist``."""
    with op.batch_alter_table("session_states") as batch_op:
        batch_op.drop_column("silent_protagonist")
