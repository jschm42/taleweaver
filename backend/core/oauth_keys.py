"""RSA signing keys for TaleWeaver's built-in OAuth authorization server."""

from __future__ import annotations

import base64
import json
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.oauth_common import random_token
from backend.core.security import encryption_util
from backend.models.oauth_key import OAuthSigningKey

SIGNING_ALGORITHM = "RS256"


def _b64url(raw: bytes) -> str:
    """Encode bytes as an unpadded base64url string."""
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_uint(value: int) -> str:
    """Encode an unsigned integer as an unpadded base64url JWK value."""
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return _b64url(raw)


def _generate_key_pair() -> tuple[dict[str, str], dict[str, str]]:
    """Create a fresh RS256 key pair in JWK form."""
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = private.private_numbers()
    public_numbers = numbers.public_numbers
    public_jwk = {
        "kty": "RSA",
        "use": "sig",
        "alg": SIGNING_ALGORITHM,
        "kid": random_token(12),
        "n": _b64url_uint(public_numbers.n),
        "e": _b64url_uint(public_numbers.e),
    }
    private_jwk = {
        "kty": "RSA",
        "kid": public_jwk["kid"],
        "n": public_jwk["n"],
        "e": public_jwk["e"],
        "d": _b64url_uint(numbers.d),
        "p": _b64url_uint(numbers.p),
        "q": _b64url_uint(numbers.q),
        "dp": _b64url_uint(numbers.dmp1),
        "dq": _b64url_uint(numbers.dmq1),
        "qi": _b64url_uint(numbers.iqmp),
    }
    return private_jwk, public_jwk


async def get_active_signing_key(db: AsyncSession) -> OAuthSigningKey:
    """Return the current signing key, creating and persisting one on first use."""
    row = (
        await db.execute(
            select(OAuthSigningKey)
            .where(OAuthSigningKey.is_active.is_(True))
            .order_by(OAuthSigningKey.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is not None:
        return row
    private_jwk, public_jwk = _generate_key_pair()
    row = OAuthSigningKey(
        kid=public_jwk["kid"],
        private_jwk_encrypted=encryption_util.encrypt_key(json.dumps(private_jwk)),
        public_jwk=public_jwk,
        is_active=True,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def get_public_jwks(db: AsyncSession) -> dict[str, Any]:
    """Return the public JWKS advertised by the built-in authorization server."""
    rows = (
        (
            await db.execute(
                select(OAuthSigningKey)
                .where(OAuthSigningKey.is_active.is_(True))
                .order_by(OAuthSigningKey.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        row = await get_active_signing_key(db)
        return {"keys": [row.public_jwk]}
    return {"keys": [row.public_jwk for row in rows]}


def sign_oauth_jwt(claims: dict[str, Any], signing_key: OAuthSigningKey) -> str:
    """Sign an OAuth JWT with the active internal RSA key."""
    private_jwk = json.loads(encryption_util.decrypt_key(signing_key.private_jwk_encrypted))
    key = RSAAlgorithm.from_jwk(json.dumps(private_jwk))
    return jwt.encode(
        claims,
        key,
        algorithm=SIGNING_ALGORITHM,
        headers={"kid": signing_key.kid},
    )


def decode_oauth_jwt(
    token: str,
    public_jwk: dict[str, str],
    *,
    audience: str | None = None,
    issuer: str | None = None,
) -> dict[str, Any]:
    """Verify an internal OAuth JWT using its published public JWK."""
    key = RSAAlgorithm.from_jwk(json.dumps(public_jwk))
    kwargs: dict[str, Any] = {
        "algorithms": [SIGNING_ALGORITHM],
        "options": {"require": ["exp", "iat", "sub"]},
    }
    if audience:
        kwargs["audience"] = audience
    if issuer:
        kwargs["issuer"] = issuer
    return jwt.decode(token, key, **kwargs)
