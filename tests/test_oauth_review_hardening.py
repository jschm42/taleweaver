"""Regression tests for the access-control and OAuth/OIDC review findings.

Covers deactivated accounts, the SSO approval queue, external client
restriction, the password-login switch, proxied public URLs, orphaned external
identities, provider errors and username sanitizing.
"""

import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from sqlalchemy import delete, select

from backend.core.auth import create_user_access_token
from backend.core.auth_settings import normalize_auth_settings
from backend.core.mcp_settings import hash_mcp_token
from backend.core.oauth_common import sha256_hex
from backend.models.external_identity import ExternalIdentity
from backend.models.oauth_client import OAuthClient
from backend.models.oauth_session import OAuthToken
from backend.models.user import User
from tests.conftest import TestSessionLocal
from tests.server_settings_helpers import seed_server_settings
from tests.test_auth_oidc_mcp_oauth import _enable_oidc, _FakeAsyncClient

pytestmark = pytest.mark.asyncio

MCP_FEATURES = {
    "read_adventures": True,
    "read_sessions": True,
    "edit_adventures": True,
    "generate_adventures": True,
    "generate_media": True,
    "diagnostics": True,
}


async def _seed_internal_oauth(db, *, features: dict | None = None) -> None:
    await seed_server_settings(
        db,
        auth_settings=normalize_auth_settings(
            {"mcp_oauth": {"internal_enabled": True, "allow_dynamic_client_registration": True}}
        ),
        mcp_settings={
            "enabled": True,
            "features": features or MCP_FEATURES,
            "allow_destructive": False,
            "allow_cross_user_access": False,
        },
    )
    await db.commit()


async def _mint_internal_tokens(
    db, user: User, *, client_id: str = "test-client", public_base: str = "http://test"
):
    """Insert a signed internal access token plus its refresh token row."""
    from backend.core.oauth_keys import get_active_signing_key, sign_oauth_jwt

    resource = f"{public_base}/mcp"
    db.add(
        OAuthClient(
            client_id=client_id,
            client_name="Test client",
            redirect_uris=["http://127.0.0.1/cb"],
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            scope="mcp:read mcp:write",
            token_endpoint_auth_method="none",
            is_confidential=False,
            is_dynamic=True,
        )
    )
    await db.flush()
    key = await get_active_signing_key(db)
    now = datetime.now(UTC)
    access = sign_oauth_jwt(
        {
            "iss": public_base,
            "sub": user.id,
            "aud": resource,
            "resource": resource,
            "client_id": client_id,
            "scope": "mcp:read",
            "token_type": "access",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(hours=1)).timestamp()),
        },
        key,
    )
    refresh = "refresh-token-for-tests"
    access_id = "token-access"
    db.add(
        OAuthToken(
            id=access_id,
            token_hash=sha256_hex(access),
            token_type="access",
            client_id=client_id,
            user_id=user.id,
            scope="mcp:read",
            resource=resource,
            expires_at=now + timedelta(hours=1),
        )
    )
    db.add(
        OAuthToken(
            id="token-refresh",
            token_hash=sha256_hex(refresh),
            token_type="refresh",
            client_id=client_id,
            user_id=user.id,
            scope="mcp:read",
            resource=resource,
            expires_at=now + timedelta(days=7),
            parent_token_id=access_id,
        )
    )
    await db.commit()
    return access, refresh


async def test_deactivated_user_loses_internal_oauth_access(client, setup_test_db):
    async with TestSessionLocal() as db:
        await _seed_internal_oauth(db)
        user = User(username="deactivate-me", hashed_password="x", role="user")
        db.add(user)
        await db.commit()
        await db.refresh(user)
        access, refresh = await _mint_internal_tokens(db, user)

    ok = await client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {access}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert ok.status_code == 200

    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).where(User.username == "deactivate-me"))).scalar_one()
        user.is_active = False
        await db.commit()

    denied = await client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {access}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert denied.status_code == 401

    refreshed = await client.post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": refresh,
            "client_id": "test-client",
        },
    )
    assert refreshed.status_code == 400
    assert refreshed.json()["detail"] == "invalid_grant"


async def test_sso_provisioning_waits_for_admin_approval(client, setup_test_db, monkeypatch):
    async with TestSessionLocal() as db:
        priv, jwks = await _enable_oidc(db)

    class FakeClient(_FakeAsyncClient):
        pass

    FakeClient.jwks = jwks
    FakeClient.priv = priv
    FakeClient.nonce = None

    from backend.api.routes import oauth_api

    monkeypatch.setattr(oauth_api.httpx, "AsyncClient", lambda *a, **k: FakeClient())

    login = await client.get("/api/auth/oidc/login?redirect=/play", follow_redirects=False)
    state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]
    async with TestSessionLocal() as db:
        from backend.models.oauth_session import ExternalAuthState

        st = (await db.execute(select(ExternalAuthState))).scalars().first()
        FakeClient.nonce = st.nonce
    callback = await client.get(
        f"/api/auth/oidc/callback?code=abc&state={state}", follow_redirects=False
    )
    code = parse_qs(urlparse(callback.headers["location"]).query)["oidc_code"][0]

    exchange = await client.post("/api/auth/oidc/exchange", json={"code": code})
    assert exchange.status_code == 403
    assert "approval" in exchange.json()["detail"].lower()

    async with TestSessionLocal() as db:
        user = (await db.execute(select(User).where(User.username == "oidcuser"))).scalar_one()
        assert user.is_active is False
        assert user.hashed_password is None

        # After approval the same account signs in through the normal flow.
        user.is_active = True
        await db.commit()
        assert create_user_access_token(user)


async def test_external_client_id_is_enforced(monkeypatch, setup_test_db):
    from backend.core import mcp_oauth

    mcp_oauth._JWKS_CACHE.clear()
    mcp_oauth._META_CACHE.clear()

    token_for = _external_token_factory(monkeypatch)
    settings_data = normalize_auth_settings(
        {
            "mcp_oauth": {
                "external_enabled": True,
                "external_issuer_url": "https://issuer.example/realms/tw",
                "external_audience": "taleweaver-mcp",
                "external_client_id": "trusted-client",
                "external_auto_provision": True,
            }
        }
    )
    async with TestSessionLocal() as db:
        await db.commit()
        allowed = await mcp_oauth.validate_external_oauth_token(
            db, token_for("trusted-client"), settings_data
        )
        assert allowed is not None

    async with TestSessionLocal() as db:
        other = await mcp_oauth.validate_external_oauth_token(
            db, token_for("other-client"), settings_data
        )
        assert other is None


def _external_token_factory(monkeypatch):
    """Return a callable minting external JWTs for a given ``azp`` claim."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    numbers = key.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "use": "sig",
        "kid": "kid-ext",
        "alg": "RS256",
        "n": _b64(numbers.n),
        "e": _b64(numbers.e),
    }

    class FakeResp:
        status_code = 200

        def __init__(self, data):
            self._data = data
            self.content = json.dumps(data).encode()

        def json(self):
            return self._data

        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url, headers=None):
            if url.endswith("/.well-known/oauth-authorization-server"):
                return FakeResp(
                    {
                        "issuer": "https://issuer.example/realms/tw",
                        "jwks_uri": "https://issuer.example/realms/tw/certs",
                    }
                )
            return FakeResp({"keys": [jwk]})

    import httpx

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)

    def mint(azp: str, username: str = "external-user") -> str:
        now = int(datetime.now(UTC).timestamp())
        return jwt.encode(
            {
                "iss": "https://issuer.example/realms/tw",
                "sub": f"sub-{azp}",
                "aud": "taleweaver-mcp",
                "azp": azp,
                "exp": now + 300,
                "iat": now,
                "scope": "mcp:read",
                "preferred_username": username,
            },
            priv_pem,
            algorithm="RS256",
            headers={"kid": "kid-ext"},
        )

    return mint


def _b64(value: int) -> str:
    import base64

    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


async def test_external_provisioning_sanitizes_usernames(monkeypatch, setup_test_db):
    from backend.core import mcp_oauth

    mcp_oauth._JWKS_CACHE.clear()
    mcp_oauth._META_CACHE.clear()

    mint = _external_token_factory(monkeypatch)
    token = mint("trusted-client", username="../../evil@example.com")
    settings_data = normalize_auth_settings(
        {
            "mcp_oauth": {
                "external_enabled": True,
                "external_issuer_url": "https://issuer.example/realms/tw",
                "external_audience": "taleweaver-mcp",
                "external_auto_provision": True,
            }
        }
    )
    async with TestSessionLocal() as db:
        principal = await mcp_oauth.validate_external_oauth_token(db, token, settings_data)
        assert principal is not None
        username = principal.user.username
        assert "/" not in username
        assert "@" not in username
        assert username.startswith("evil")


async def test_orphaned_external_identity_is_relinked(client, setup_test_db):
    from backend.core.oidc_client import link_or_create_user

    oidc = {"auto_approve_users": True}
    claims = {"sub": "sub-orphan", "iss": "https://issuer.example/realms/tw"}
    async with TestSessionLocal() as db:
        first = await link_or_create_user(db, claims, "https://issuer.example/realms/tw", oidc)
        await db.commit()
        await db.refresh(first)
        user_id = first.id

        # Simulate SQLite without foreign key enforcement: the identity survives.
        await db.execute(delete(User).where(User.id == user_id))
        await db.commit()

        second = await link_or_create_user(db, claims, "https://issuer.example/realms/tw", oidc)
        await db.commit()
        await db.refresh(second)
        assert second.id != user_id
        identities = (
            (
                await db.execute(
                    select(ExternalIdentity).where(ExternalIdentity.subject == "sub-orphan")
                )
            )
            .scalars()
            .all()
        )
        assert len(identities) == 1
        assert identities[0].user_id == second.id


async def test_password_switch_blocks_register_recover_and_reset(client, setup_test_db):
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db, auth_settings=normalize_auth_settings({"password_login_enabled": False})
        )
        db.add(User(username="locked-out", hashed_password="x", role="user"))
        await db.commit()

    register = await client.post(
        "/api/auth/register",
        json={"username": "newbie", "email": "new@example.com", "password": "Sup3rSecret!42"},
    )
    assert register.status_code == 403

    recover = await client.post(
        "/api/auth/recover",
        json={"username": "locked-out", "recovery_code": "code", "new_password": "Sup3rSecret!42"},
    )
    assert recover.status_code == 403

    reset = await client.post(
        "/api/auth/reset-password", json={"token": "token", "new_password": "Sup3rSecret!42"}
    )
    assert reset.status_code == 403


async def test_disable_password_login_requires_linked_admin(client, setup_test_db):
    async with TestSessionLocal() as db:
        admin = User(username="root", hashed_password="x", role="admin")
        db.add(admin)
        await db.commit()
        await db.refresh(admin)
        token = create_user_access_token(admin)

    payload = {
        "password_login_enabled": True,
        "oidc": {
            "enabled": True,
            "issuer_url": "https://issuer.example/realms/tw",
            "client_id": "tw-client",
            "client_secret": "secret",
            "disable_password_login": True,
        },
    }
    blocked = await client.post(
        "/api/settings/auth", json=payload, headers={"Authorization": f"Bearer {token}"}
    )
    assert blocked.status_code == 400
    assert "admin" in blocked.json()["detail"].lower()

    async with TestSessionLocal() as db:
        admin = (await db.execute(select(User).where(User.username == "root"))).scalar_one()
        admin.is_active = True
        db.add(
            ExternalIdentity(
                user_id=admin.id,
                issuer="https://issuer.example/realms/tw",
                subject="admin-sub",
            )
        )
        await db.commit()

    allowed = await client.post(
        "/api/settings/auth", json=payload, headers={"Authorization": f"Bearer {token}"}
    )
    assert allowed.status_code == 200
    assert allowed.json()["password_login_enabled"] is False


async def test_public_base_url_keeps_tokens_and_metadata_consistent(
    client, setup_test_db, monkeypatch
):
    from backend.core.config import settings

    monkeypatch.setattr(settings, "PUBLIC_BASE_URL", "https://tw.example.com")
    async with TestSessionLocal() as db:
        await _seed_internal_oauth(db)
        user = User(username="proxied", hashed_password="x", role="admin")
        db.add(user)
        await db.commit()
        await db.refresh(user)
        access, _ = await _mint_internal_tokens(db, user, public_base="https://tw.example.com")

    meta = await client.get("/.well-known/oauth-authorization-server")
    assert meta.json()["issuer"] == "https://tw.example.com"
    protected = await client.get("/.well-known/oauth-protected-resource")
    assert protected.json()["resource"] == "https://tw.example.com/mcp"

    res = await client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {access}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert res.status_code == 200

    unauthorized = await client.post(
        "/mcp",
        headers={"Authorization": "Bearer not-a-token"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    www = unauthorized.headers.get("www-authenticate", "")
    assert 'resource_metadata="https://tw.example.com/.well-known/oauth-protected-resource"' in www


async def test_oidc_callback_reports_provider_error(client, setup_test_db, monkeypatch):
    async with TestSessionLocal() as db:
        await _enable_oidc(db)
    from backend.api.routes import oauth_api

    monkeypatch.setattr(oauth_api.httpx, "AsyncClient", lambda *a, **k: _FakeAsyncClient())
    res = await client.get(
        "/api/auth/oidc/callback?error=access_denied&error_description=User+cancelled",
        follow_redirects=False,
    )
    assert res.status_code == 302
    location = urlparse(res.headers["location"])
    assert location.path == "/login"
    assert parse_qs(location.query)["auth_error"][0]


async def test_oidc_callback_reports_bad_id_token(client, setup_test_db, monkeypatch):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    async with TestSessionLocal() as db:
        priv, jwks = await _enable_oidc(db)

    # Sign the ID token with a key the provider never published.
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_pem = other_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()

    class ForgedClient(_FakeAsyncClient):
        pass

    ForgedClient.jwks = jwks
    ForgedClient.priv = priv
    ForgedClient.nonce = None

    async def forged_post(self, url, data=None, headers=None):
        now = int(datetime.now(UTC).timestamp())
        forged = jwt.encode(
            {
                "iss": "https://issuer.example/realms/tw",
                "sub": "sub-123",
                "aud": "tw-client",
                "exp": now + 300,
                "iat": now,
                "nonce": data.get("nonce") if data else None,
            },
            other_pem,
            algorithm="RS256",
            headers={"kid": "kid1"},
        )
        from tests.test_auth_oidc_mcp_oauth import _Resp

        return _Resp(200, {"access_token": "a", "id_token": forged})

    monkeypatch.setattr(ForgedClient, "post", forged_post)
    from backend.api.routes import oauth_api

    monkeypatch.setattr(oauth_api.httpx, "AsyncClient", lambda *a, **k: ForgedClient())

    login = await client.get("/api/auth/oidc/login?redirect=/play", follow_redirects=False)
    state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]
    async with TestSessionLocal() as db:
        from backend.models.oauth_session import ExternalAuthState

        st = (await db.execute(select(ExternalAuthState))).scalars().first()
        ForgedClient.nonce = st.nonce

    res = await client.get(
        f"/api/auth/oidc/callback?code=abc&state={state}", follow_redirects=False
    )
    assert res.status_code == 302
    location = urlparse(res.headers["location"])
    assert location.path == "/login"
    assert "auth_error" in parse_qs(location.query)


async def test_static_mcp_token_rejects_deactivated_user(client, setup_test_db):
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db,
            mcp_settings={
                "enabled": True,
                "features": MCP_FEATURES,
                "allow_destructive": False,
                "allow_cross_user_access": False,
            },
        )
        user = User(username="static-user", hashed_password="x", role="user", is_active=False)
        db.add(user)
        await db.commit()
        await db.refresh(user)
        plain = "tw_mcp_deactivatedtoken1234567890"
        from backend.models.mcp_token import McpToken

        db.add(
            McpToken(
                user_id=user.id,
                name="t",
                token_prefix=plain[:12],
                token_hash=hash_mcp_token(plain),
                allowed_features=None,
            )
        )
        await db.commit()

    res = await client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {plain}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert res.status_code == 401


async def test_discover_oauth_authorization_server_redacts_url_in_debug_log(monkeypatch, caplog):
    import logging

    from backend.core import oauth_common

    oauth_common._JSON_CACHE.clear()
    secret_issuer = "https://user:super-secret@issuer.example/realms/tw"
    seen_urls: list[str] = []

    async def fake_fetch_json(url: str, **_kwargs):
        seen_urls.append(url)
        if url.endswith("/.well-known/oauth-authorization-server"):
            raise RuntimeError(f"Connection failed for {url}")
        return {"issuer": secret_issuer, "jwks_uri": "https://issuer.example/jwks"}

    monkeypatch.setattr(oauth_common, "fetch_json", fake_fetch_json)

    with caplog.at_level(logging.DEBUG, logger="backend.core.oauth_common"):
        meta = await oauth_common.discover_oauth_authorization_server(secret_issuer)

    assert meta["jwks_uri"] == "https://issuer.example/jwks"
    assert seen_urls == [
        f"{secret_issuer}/.well-known/oauth-authorization-server",
        f"{secret_issuer}/.well-known/openid-configuration",
    ]
    assert "/.well-known/oauth-authorization-server" in caplog.text
    assert "super-secret" not in caplog.text
    assert "issuer.example" not in caplog.text
