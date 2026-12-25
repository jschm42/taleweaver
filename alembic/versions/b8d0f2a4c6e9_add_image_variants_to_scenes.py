"""add image variants (dawn, dusk, night) to scenes

Revision ID: b8d0f2a4c6e9
Revises: a7c9e1b3d5f8
Create Date: 2026-12-25 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b8d0f2a4c6e9"
down_revision: Union[str, Sequence[str], None] = "a7c9e1b3d5f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # docs/specs/scene_image_variants.md; NULL = the scene has only its day image.
    with op.batch_alter_table("world_scenes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("image_variants", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("world_scenes", schema=None) as batch_op:
        batch_op.drop_column("image_variants")
