"""The Alembic history has exactly one head.

Two branches that each add a migration from the same parent leave two heads after both are merged;
``alembic upgrade head`` (Docker entrypoint, setup scripts) then refuses to run. Join them with
``alembic merge``.
"""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

ROOT = Path(__file__).resolve().parents[1]


def test_alembic_has_a_single_head():
    # Arrange
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))

    # Act
    heads = ScriptDirectory.from_config(config).get_heads()

    # Assert
    assert len(heads) == 1, f"Several Alembic heads, join them with `alembic merge`: {heads}"
