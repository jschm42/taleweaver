"""detach the world rows of imported sessions from their template

Revision ID: c9e1a3b5d7f0
Revises: b8d0f2a4c6e9
Create Date: 2026-12-26 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c9e1a3b5d7f0"
down_revision: Union[str, Sequence[str], None] = "b8d0f2a4c6e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_WORLD_TABLES = ("world_scenes", "world_exits", "world_entities")


def upgrade() -> None:
    # The session importer stored both ids, so template queries (reset, delete, editor, export)
    # also matched the rows of imported sessions. Started sessions never carried a template id.
    for name in _WORLD_TABLES:
        table = sa.table(name, sa.column("template_id"), sa.column("session_id"))
        op.execute(
            table.update()
            .where(table.c.session_id.is_not(None), table.c.template_id.is_not(None))
            .values(template_id=None)
        )


def downgrade() -> None:
    # Data only: which rows carried a template id is not recorded, and nothing needs it.
    pass
