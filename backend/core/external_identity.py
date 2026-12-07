"""Link external OIDC/OAuth identities to local users.

Both the interactive SSO login and the external MCP token path resolve the same
``(issuer, subject)`` pair, so linking, username sanitizing and provisioning live
here instead of being duplicated in each caller.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.external_identity import ExternalIdentity
from backend.models.user import User

MAX_USERNAME_LENGTH = 50
_USERNAME_EXTRA_CHARS = "._- "


def pick_claim(claims: dict[str, Any], *keys: str) -> Optional[str]:
    """Return the first non-empty string claim from ``keys``."""
    for key in keys:
        value = claims.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def sanitize_username(raw: Optional[str], fallback: str) -> str:
    """Reduce a username claim to a safe, bounded local username.

    Claims like ``../../evil`` or ``a@b.com`` must not end up verbatim in the
    database or in URLs (see ``.claude/rules/security.md``).
    """
    candidate = "".join(
        char for char in (raw or "") if char.isalnum() or char in _USERNAME_EXTRA_CHARS
    )
    candidate = " ".join(candidate.split())[:MAX_USERNAME_LENGTH].strip(_USERNAME_EXTRA_CHARS)
    return candidate or fallback


async def unique_username(db: AsyncSession, base: str) -> str:
    """Return ``base`` or a numbered variant that is still free."""
    candidate = base
    index = 1
    while (await db.execute(select(User.id).where(User.username == candidate))).first() is not None:
        suffix = f"-{index}"
        candidate = f"{base[: MAX_USERNAME_LENGTH - len(suffix)]}{suffix}"
        index += 1
    return candidate


async def resolve_linked_user(db: AsyncSession, issuer: str, subject: str) -> Optional[User]:
    """Return the user linked to an external identity, if the link is still valid.

    SQLite does not enforce ``ON DELETE CASCADE`` unless foreign keys are enabled,
    so a deleted user can leave an orphaned identity row behind. That row is
    removed here; otherwise re-provisioning would violate the
    ``(issuer, subject)`` unique constraint.
    """
    row = (
        await db.execute(
            select(ExternalIdentity).where(
                ExternalIdentity.issuer == issuer,
                ExternalIdentity.subject == subject,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        return None
    user = await db.get(User, row.user_id)
    if user is not None:
        return user
    await db.delete(row)
    await db.flush()
    return None


async def create_linked_user(
    db: AsyncSession,
    *,
    issuer: str,
    subject: str,
    claims: dict[str, Any],
    username_claim: str = "preferred_username",
    email_claim: str = "email",
    name_claim: str = "name",
    is_active: bool = False,
) -> User:
    """Create a passwordless local user plus its external identity link."""
    fallback = f"oidc_{subject[:12]}"
    raw_username = pick_claim(claims, username_claim, "preferred_username", "email", "name")
    username = await unique_username(db, sanitize_username(raw_username, fallback))
    user = User(
        username=username,
        hashed_password=None,
        role="user",
        is_active=is_active,
    )
    db.add(user)
    await db.flush()
    db.add(
        ExternalIdentity(
            provider="oidc",
            issuer=issuer,
            subject=subject,
            email=pick_claim(claims, email_claim, "email"),
            name=pick_claim(claims, name_claim, "name"),
            username_hint=username,
            user_id=user.id,
        )
    )
    return user
