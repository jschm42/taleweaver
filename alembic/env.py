from __future__ import annotations

import logging
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

import backend.models.adventure_template  # noqa: F401
import backend.models.avatar  # noqa: F401
import backend.models.chat  # noqa: F401
import backend.models.external_identity  # noqa: F401
import backend.models.game_session  # noqa: F401
import backend.models.mcp_token  # noqa: F401
import backend.models.oauth_client  # noqa: F401
import backend.models.oauth_key  # noqa: F401
import backend.models.oauth_pending  # noqa: F401
import backend.models.oauth_session  # noqa: F401
import backend.models.server_settings  # noqa: F401
import backend.models.session_state  # noqa: F401

# Import all models so metadata is fully registered for autogenerate.
import backend.models.user  # noqa: F401
import backend.models.user_character  # noqa: F401
import backend.models.user_music  # noqa: F401
import backend.models.world_entity  # noqa: F401
import backend.models.world_map  # noqa: F401
from alembic import context
from backend.core.config import settings
from backend.models.base import Base

config = context.config

# Inside the running app logging is already set up; the ini file would raise the root level to WARN
# and hide every info line of the server log.
if config.config_file_name is not None and not logging.getLogger().handlers:
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def _sync_database_url(url: str) -> str:
    """Converts async SQLAlchemy URLs to sync URLs for Alembic operations."""
    return url.replace("+aiosqlite", "")


config.set_main_option("sqlalchemy.url", _sync_database_url(settings.DATABASE_URL))
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        render_as_batch=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            render_as_batch=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
