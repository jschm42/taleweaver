"""add selectable heroes to adventure templates

Adventures may offer hero presets next to the default hero (the template avatar), choose
whether the player picks one at session start, and add starting-kit items per hero tag.
Existing adventures keep playing their default hero (all columns empty = ``fixed`` mode).

Revision ID: f3b5d7e9a1c2
Revises: e8c9d1a2b3f4
Create Date: 2026-12-03 16:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f3b5d7e9a1c2"
down_revision: Union[str, Sequence[str], None] = "e8c9d1a2b3f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = ("character_presets", "character_selection", "starting_kit_extras")


def upgrade() -> None:
    with op.batch_alter_table("adventure_templates", schema=None) as batch_op:
        for column in _COLUMNS:
            batch_op.add_column(sa.Column(column, sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("adventure_templates", schema=None) as batch_op:
        for column in reversed(_COLUMNS):
            batch_op.drop_column(column)
