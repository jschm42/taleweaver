"""The default adventures every user starts with, installed from the built-in library source.

The package itself contains no adventures. The client asks for the defaults after the first
sign-in (``POST /adventures/import-defaults``), so a slow or missing connection never holds
up the sign-in. The ``has_imported_defaults`` flag is claimed atomically, so parallel
requests (several Gunicorn workers) install only once, and it is released again when the
installation fails, so the next visit retries.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.content_rating import AgeRatingPolicyError, check_age_rating_allowed
from backend.engine.adventures.adventure_import_support import find_existing_template
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.services.adventure_library.catalog import LibraryError, LibraryService
from backend.services.adventure_library.installer import AdventureInstallError, install_entry
from backend.services.adventure_library.source_access import Sources, load_sources
from backend.services.adventure_library.sources import BUILTIN_SOURCE_ID, find_source

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DefaultAdventure:
    """A library adventure named by its ``origin_id``; the title finds copies without one."""

    origin_id: str
    title: str


DEFAULT_ADVENTURES = (
    DefaultAdventure(origin_id="b3a7bbda-c0ae-432c-bd6f-50bdd34d6ee1", title="The Architect"),
)


async def find_installed(
    db: AsyncSession, owner_id: str, adventure: DefaultAdventure
) -> AdventureTemplate | None:
    """The user's copy of a default adventure, if there is one."""
    return await find_existing_template(db, owner_id, adventure.title, adventure.origin_id)


def _builtin_service(sources: Sources) -> LibraryService | None:
    """The built-in source; None when the admin switched it off."""
    source = find_source(sources.sources, BUILTIN_SOURCE_ID)
    return LibraryService(source=source) if source else None


async def _install(
    db: AsyncSession,
    service: LibraryService,
    sources: Sources,
    adventure: DefaultAdventure,
    owner_id: str,
) -> bool:
    try:
        entry = service.resolve_entry(await service.get_library(), adventure.origin_id)
        if entry is None:
            logger.error("The adventure library does not list '%s'.", adventure.title)
            return False
        check_age_rating_allowed(
            entry.age_rating,
            max_age_rating=sources.config.max_age_rating,
            allow_unrated=sources.config.allow_unrated,
        )
        await install_entry(db, entry, owner_id=owner_id, service=service)
    except (LibraryError, AdventureInstallError, AgeRatingPolicyError) as exc:
        logger.warning("Default adventure '%s' was not installed: %s", adventure.title, exc)
        return False
    except Exception:
        logger.exception("Installing default adventure '%s' crashed.", adventure.title)
        await db.rollback()
        return False
    return True


async def import_default_adventures(
    db: AsyncSession, owner_id: str, overwrite: bool = False
) -> bool:
    """Install every default adventure; True when all of them are present afterwards.

    Copies the user already has stay untouched unless ``overwrite`` is set.
    """
    missing = [
        adventure
        for adventure in DEFAULT_ADVENTURES
        if overwrite or await find_installed(db, owner_id, adventure) is None
    ]
    if not missing:
        return True
    sources = await load_sources(db)
    service = _builtin_service(sources)
    if service is None:
        logger.info("No default adventures: the built-in library source is switched off.")
        return False
    results = [await _install(db, service, sources, item, owner_id) for item in missing]
    return all(results)


async def _set_flag(db: AsyncSession, user_id: str, value: bool) -> bool:
    """Flip ``has_imported_defaults``; True when this call changed it."""
    result = await db.execute(
        update(User)
        .where(User.id == user_id, User.has_imported_defaults.is_(not value))
        .values(has_imported_defaults=value)
    )
    await db.commit()
    return result.rowcount == 1


async def ensure_default_adventures(db: AsyncSession, user: User) -> bool | None:
    """Install the default adventures once per user.

    True: installed by this call. False: failed, the next call retries. None: nothing to do,
    because they were installed before or another request is installing them right now.
    """
    user_id = user.id
    if user.has_imported_defaults or not await _set_flag(db, user_id, True):
        return None
    logger.info("Installing the default adventures for user %s.", user_id)
    installed = False
    try:
        installed = await import_default_adventures(db, user_id)
    finally:
        # Also after a cancelled request, or the user would never get them.
        if not installed:
            await _set_flag(db, user_id, False)
    return installed
