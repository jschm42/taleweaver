"""Migrations that run inside the app leave its logging as it is."""

import logging

from backend.core import database
from backend.core.config import settings


def test_migrations_keep_the_app_log_level(tmp_path, monkeypatch):
    # Arrange
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path}/t.db")
    root = logging.getLogger()
    monkeypatch.setattr(root, "level", logging.INFO)
    handlers = list(root.handlers)

    # Act
    database.run_db_migrations()

    # Assert
    assert root.level == logging.INFO
    assert root.handlers == handlers
