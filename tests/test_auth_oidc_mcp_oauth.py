import base64
import json
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from jwt.algorithms import RSAAlgorithm

from backend.core.auth_settings import normalize_auth_settings
from backend.core.oauth_common import pkce_s256
from backend.core.security import encryption_util
from backend.models.external_identity import ExternalIdentity
from backend.models.user import User
from tests.conftest import TestSessionLocal
from tests.server_settings_helpers import seed_server_settings

pytestmark = pytest.mark.asyncio


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _make_rsa_jwt(private_key_pem: str, kid: str, claims: dict) -> str:
    return jwt.encode(claims, private_key_pem, algorithm="RS256", headers={"kid": kid})


async def _enable_oidc(db, *, auto_approve_users: bool = False, **oidc_overrides):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    pub = key.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "use": "sig",
        "kid": "kid1",
        "alg": "RS256",
        "n": _b64url(pub.n.to_bytes((pub.n.bit_length() + 7) // 8, "big")),
        "e": _b64url(pub.e.to_bytes((pub.e.bit_length() + 7) // 8, "big")),
    }
    auth = normalize_auth_settings(
        {
            "password_login_enabled": True,
            "oidc": {
                "enabled": True,
                "issuer_url": "https://issuer.example/realms/tw",
                "client_id": "tw-client",
                "client_secret_encrypted": encryption_util.encrypt_key("secret"),
                "scopes": ["openid", "profile", "email"],
                "auto_discover": True,
                "pkce_s256": True,
                "disable_password_login": False,
                "auto_approve_users": auto_approve_users,
                **oidc_overrides,
            },
            "mcp_oauth": {
                "internal_enabled": True,
                "allow_dynamic_client_registration": True,
                "external_enabled": True,
                "external_issuer_url": "https://issuer.example/realms/tw",
                "external_audience": "taleweaver-mcp",
            },
        }
    )
    await seed_server_settings(db, auth_settings=auth)
    await db.commit()
    return priv, {"keys": [jwk]}


class _Resp:
    def __init__(self, status_code=200, json_data=None, text=""):
        self.status_code = status_code
        self._json = json_data or {}
        self.text = text or json.dumps(self._json)
        self.content = self.text.encode("utf-8")

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.text)


class _FakeAsyncClient:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, url, headers=None):
        jwks = getattr(self, "jwks", None)
        if url.endswith("/.well-known/openid-configuration"):
            return _Resp(
                200,
                {
                    "issuer": "https://issuer.example/realms/tw",
                    "authorization_endpoint": "https://issuer.example/realms/tw/protocol/openid-connect/auth",
                    "token_endpoint": "https://issuer.example/realms/tw/protocol/openid-connect/token",
                    "jwks_uri": "https://issuer.example/realms/tw/protocol/openid-connect/certs",
                    "userinfo_endpoint": "https://issuer.example/realms/tw/protocol/openid-connect/userinfo",
                },
            )
        if url.endswith("/certs"):
            return _Resp(200, jwks)
        raise AssertionError(url)

    async def post(self, url, data=None, headers=None):
        if url.endswith("/token"):
            assert data["code_verifier"]
            assert data["client_secret"] == "secret"
            now = int(datetime.now(UTC).timestamp())
            id_token = _make_rsa_jwt(
                self.priv,
                "kid1",
                {
                    "iss": "https://issuer.example/realms/tw",
                    "sub": "sub-123",
                    "aud": "tw-client",
                    "exp": now + 300,
                    "iat": now,
                    "nonce": data.get("nonce") or self.nonce,
                    "preferred_username": "oidcuser",
                    "email": "oidc@example.com",
                    "name": "OIDC User",
                },
            )
            return _Resp(
                200, {"access_token": "ext-access", "id_token": id_token, "token_type": "Bearer"}
            )
        raise AssertionError(url)


async def test_bootstrap_status_includes_auth(client, setup_test_db):
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db, auth_settings=normalize_auth_settings({"password_login_enabled": False})
        )
        await db.commit()
    res = await client.get("/api/auth/bootstrap-status")
    assert res.status_code == 200
    body = res.json()
    assert body["auth"]["password_login_enabled"] is False


async def test_password_login_can_be_disabled(client, setup_test_db):
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db, auth_settings=normalize_auth_settings({"password_login_enabled": False})
        )
        db.add(User(username="alice", hashed_password=None, role="user"))
        await db.commit()
    res = await client.post("/api/auth/token", data={"username": "alice", "password": "pw"})
    assert res.status_code == 403


async def test_oidc_login_creates_passwordless_user(client, setup_test_db, monkeypatch):
    async with TestSessionLocal() as db:
        priv, jwks = await _enable_oidc(db, auto_approve_users=True)

    class FakeClient(_FakeAsyncClient):
        pass

    FakeClient.jwks = jwks
    FakeClient.priv = priv
    FakeClient.nonce = None

    from backend.api.routes import oauth_api

    monkeypatch.setattr(oauth_api.httpx, "AsyncClient", lambda *a, **k: FakeClient())

    login = await client.get("/api/auth/oidc/login?redirect=/play", follow_redirects=False)
    assert login.status_code == 302
    loc = login.headers["location"]
    qs = parse_qs(urlparse(loc).query)
    state = qs["state"][0]
    async with TestSessionLocal() as db:
        from backend.models.oauth_session import ExternalAuthState

        st = (
            (await db.execute(__import__("sqlalchemy").select(ExternalAuthState))).scalars().first()
        )
        FakeClient.nonce = st.nonce
    callback = await client.get(
        f"/api/auth/oidc/callback?code=abc&state={state}", follow_redirects=False
    )
    assert callback.status_code == 302
    location = callback.headers["location"]
    parsed = urlparse(location)
    assert parsed.path == "/play"
    params = parse_qs(parsed.query)
    assert "oidc_code" in params
    assert "access_token" not in location

    exchange = await client.post("/api/auth/oidc/exchange", json={"code": params["oidc_code"][0]})
    assert exchange.status_code == 200
    assert "access_token" in exchange.json()

    async with TestSessionLocal() as db:
        user = (
            await db.execute(
                __import__("sqlalchemy").select(User).where(User.username == "oidcuser")
            )
        ).scalar_one()
        assert user.hashed_password is None
        ext = (
            await db.execute(
                __import__("sqlalchemy")
                .select(ExternalIdentity)
                .where(ExternalIdentity.user_id == user.id)
            )
        ).scalar_one()
        assert ext.subject == "sub-123"


async def test_oidc_login_rejects_open_redirect(client, setup_test_db, monkeypatch):
    async with TestSessionLocal() as db:
        await _enable_oidc(db)
    from backend.api.routes import oauth_api

    monkeypatch.setattr(oauth_api.httpx, "AsyncClient", lambda *a, **k: _FakeAsyncClient())
    login = await client.get(
        "/api/auth/oidc/login?redirect=https://evil.example", follow_redirects=False
    )
    assert login.status_code == 302
    async with TestSessionLocal() as db:
        from backend.models.oauth_session import ExternalAuthState

        st = (
            (await db.execute(__import__("sqlalchemy").select(ExternalAuthState))).scalars().first()
        )
        assert st.redirect_to == "/"


async def test_mcp_oauth_metadata_and_dcr_and_internal_token(client, setup_test_db):
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db,
            auth_settings=normalize_auth_settings(
                {"mcp_oauth": {"internal_enabled": True, "allow_dynamic_client_registration": True}}
            ),
            mcp_settings={
                "enabled": True,
                "features": {
                    "read_adventures": True,
                    "read_sessions": True,
                    "edit_adventures": False,
                    "generate_adventures": False,
                    "generate_media": False,
                    "diagnostics": True,
                },
                "allow_destructive": False,
                "allow_cross_user_access": False,
            },
        )
        db.add(User(username="admin", hashed_password="x", role="admin"))
        await db.commit()

    pr = await client.get("/.well-known/oauth-protected-resource")
    assert pr.status_code == 200
    assert pr.json()["authorization_servers"]

    as_meta = await client.get("/.well-known/oauth-authorization-server")
    assert as_meta.status_code == 200
    assert as_meta.json()["id_token_signing_alg_values_supported"] == ["RS256"]
    assert as_meta.json()["authorization_response_iss_parameter_supported"] is True

    jwks_res = await client.get(as_meta.json()["jwks_uri"])
    assert jwks_res.status_code == 200
    jwks = jwks_res.json()
    assert len(jwks["keys"]) >= 1
    assert jwks["keys"][0]["alg"] == "RS256"
    assert jwks["keys"][0]["kid"]

    reg = await client.post(
        "/oauth/register",
        json={
            "client_name": "Test",
            "redirect_uris": ["http://127.0.0.1/cb"],
            "token_endpoint_auth_method": "none",
        },
    )
    assert reg.status_code == 200
    client_id = reg.json()["client_id"]

    # Create auth code directly by calling authorize decision with logged-in user token
    from backend.core.auth import create_access_token

    user_token = create_access_token({"sub": "admin"})
    verifier = "verifier-123456789012345678901234567890"
    challenge = pkce_s256(verifier)
    authorize = await client.get(
        "/oauth/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": "http://127.0.0.1/cb",
            "state": "s",
            "scope": "mcp:read openid",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "resource": pr.json()["resource"],
        },
        headers={"Authorization": f"Bearer {user_token}"},
        follow_redirects=False,
    )
    assert authorize.status_code == 302
    pending_loc = urlparse(authorize.headers["location"])
    request_id = parse_qs(pending_loc.query)["request_id"][0]
    pending = await client.get(
        f"/api/oauth/authorize/pending/{request_id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert pending.status_code == 200
    csrf = pending.json()["csrf_token"]
    decision = await client.post(
        "/api/oauth/authorize/decision",
        headers={"Authorization": f"Bearer {user_token}"},
        json={"request_id": request_id, "csrf_token": csrf, "approve": True},
    )
    assert decision.status_code == 200
    auth_query = parse_qs(urlparse(decision.json()["redirect_to"]).query)
    code = auth_query["code"][0]
    assert auth_query["iss"] == ["http://test"]
    tok = await client.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": "http://127.0.0.1/cb",
            "client_id": client_id,
            "code_verifier": verifier,
            "resource": pr.json()["resource"],
        },
    )
    assert tok.status_code == 200
    access = tok.json()["access_token"]

    claims = jwt.decode(
        access,
        RSAAlgorithm.from_jwk(json.dumps(jwks["keys"][0])),
        algorithms=["RS256"],
        audience=pr.json()["resource"],
        issuer=as_meta.json()["issuer"],
    )
    assert "mcp:read" in claims["scope"].split()

    mcp = await client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {access}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert mcp.status_code == 200
    names = {t["name"] for t in mcp.json()["result"]["tools"]}
    assert "list_adventures" in names
    assert "apply_adventure_changes" not in names


async def test_internal_oauth_endpoints_require_enablement(client, setup_test_db):
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db, auth_settings=normalize_auth_settings({"mcp_oauth": {"internal_enabled": False}})
        )
        await db.commit()
    for path in [
        "/.well-known/oauth-protected-resource",
        "/.well-known/oauth-authorization-server",
        "/.well-known/openid-configuration",
        "/oauth/jwks",
    ]:
        res = await client.get(path)
        assert res.status_code == 404, path
    res = await client.post("/oauth/token", data={"grant_type": "authorization_code"})
    assert res.status_code == 404


async def test_external_mcp_jwt_validation_uses_jwks(monkeypatch, setup_test_db):
    from backend.core import mcp_oauth

    mcp_oauth._JWKS_CACHE.clear()
    mcp_oauth._META_CACHE.clear()

    priv, jwks = await _enable_oidc.__wrapped__(None) if False else (None, None)
    # Build local RSA key/JWKS
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    pub = key.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "use": "sig",
        "kid": "kid-ext",
        "alg": "RS256",
        "n": _b64url(pub.n.to_bytes((pub.n.bit_length() + 7) // 8, "big")),
        "e": _b64url(pub.e.to_bytes((pub.e.bit_length() + 7) // 8, "big")),
    }

    class FakeResp:
        def __init__(self, data):
            self._data = data
            self.status_code = 200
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
            if url.endswith("/certs"):
                return FakeResp({"keys": [jwk]})
            raise AssertionError(url)

    import httpx

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)

    now = int(datetime.now(UTC).timestamp())
    token = jwt.encode(
        {
            "iss": "https://issuer.example/realms/tw",
            "sub": "external-sub",
            "aud": "taleweaver-mcp",
            "exp": now + 300,
            "iat": now,
            "scope": "mcp:read",
        },
        priv_pem,
        algorithm="RS256",
        headers={"kid": "kid-ext"},
    )
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db,
            auth_settings=normalize_auth_settings(
                {
                    "mcp_oauth": {
                        "external_enabled": True,
                        "external_issuer_url": "https://issuer.example/realms/tw",
                        "external_audience": "taleweaver-mcp",
                        "external_auto_provision": True,
                    }
                }
            ),
        )
        await db.commit()
        from backend.core.mcp_oauth import validate_external_oauth_token

        principal = await validate_external_oauth_token(
            db,
            token,
            normalize_auth_settings(
                {
                    "mcp_oauth": {
                        "external_enabled": True,
                        "external_issuer_url": "https://issuer.example/realms/tw",
                        "external_audience": "taleweaver-mcp",
                        "external_auto_provision": True,
                    }
                }
            ),
        )
        assert principal is not None
        assert principal.user.username


async def test_mcp_oauth_scope_fallback_is_read_only(client, setup_test_db):
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db,
            auth_settings=normalize_auth_settings(
                {"mcp_oauth": {"internal_enabled": True, "allow_dynamic_client_registration": True}}
            ),
            mcp_settings={
                "enabled": True,
                "features": {
                    "read_adventures": True,
                    "read_sessions": True,
                    "edit_adventures": True,
                    "generate_adventures": True,
                    "generate_media": True,
                    "diagnostics": True,
                },
                "allow_destructive": False,
                "allow_cross_user_access": False,
            },
        )
        db.add(User(username="admin2", hashed_password="x", role="admin"))
        await db.commit()
    reg = await client.post(
        "/oauth/register",
        json={
            "client_name": "T",
            "redirect_uris": ["http://127.0.0.1/cb"],
            "token_endpoint_auth_method": "none",
        },
    )
    client_id = reg.json()["client_id"]
    from backend.core.auth import create_access_token

    user_token = create_access_token({"sub": "admin2"})
    verifier = "verifier-123456789012345678901234567890"
    challenge = pkce_s256(verifier)
    pr = await client.get("/.well-known/oauth-protected-resource")
    authorize = await client.get(
        "/oauth/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": "http://127.0.0.1/cb",
            "state": "s",
            "scope": "openid",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "resource": pr.json()["resource"],
        },
        headers={"Authorization": f"Bearer {user_token}"},
        follow_redirects=False,
    )
    request_id = parse_qs(urlparse(authorize.headers["location"]).query)["request_id"][0]
    pending = await client.get(
        f"/api/oauth/authorize/pending/{request_id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    decision = await client.post(
        "/api/oauth/authorize/decision",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "request_id": request_id,
            "csrf_token": pending.json()["csrf_token"],
            "approve": True,
        },
    )
    code = parse_qs(urlparse(decision.json()["redirect_to"]).query)["code"][0]
    tok = await client.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": "http://127.0.0.1/cb",
            "client_id": client_id,
            "code_verifier": verifier,
            "resource": pr.json()["resource"],
        },
    )
    access = tok.json()["access_token"]
    mcp = await client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {access}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    names = {t["name"] for t in mcp.json()["result"]["tools"]}
    assert "list_adventures" in names
    assert "apply_adventure_changes" not in names


async def test_oauth_authorize_requires_consent_and_csrf(client, setup_test_db):
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db,
            auth_settings=normalize_auth_settings(
                {"mcp_oauth": {"internal_enabled": True, "allow_dynamic_client_registration": True}}
            ),
            mcp_settings={
                "enabled": True,
                "features": {
                    "read_adventures": True,
                    "read_sessions": True,
                    "edit_adventures": False,
                    "generate_adventures": False,
                    "generate_media": False,
                    "diagnostics": True,
                },
                "allow_destructive": False,
                "allow_cross_user_access": False,
            },
        )
        db.add(User(username="admin3", hashed_password="x", role="admin"))
        await db.commit()
    reg = await client.post(
        "/oauth/register",
        json={
            "client_name": "T",
            "redirect_uris": ["http://127.0.0.1/cb"],
            "token_endpoint_auth_method": "none",
        },
    )
    client_id = reg.json()["client_id"]
    from backend.core.auth import create_access_token

    token = create_access_token({"sub": "admin3"})
    verifier = "verifier-123456789012345678901234567890"
    challenge = pkce_s256(verifier)
    pr = await client.get("/.well-known/oauth-protected-resource")
    authorize = await client.get(
        "/oauth/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": "http://127.0.0.1/cb",
            "state": "s",
            "scope": "mcp:read",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "resource": pr.json()["resource"],
        },
        headers={"Authorization": f"Bearer {token}"},
        follow_redirects=False,
    )
    assert authorize.status_code == 302
    assert "/oauth/consent" in authorize.headers["location"]
    request_id = parse_qs(urlparse(authorize.headers["location"]).query)["request_id"][0]
    pending = await client.get(
        f"/api/oauth/authorize/pending/{request_id}", headers={"Authorization": f"Bearer {token}"}
    )
    assert pending.status_code == 200
    bad = await client.post(
        "/api/oauth/authorize/decision",
        headers={"Authorization": f"Bearer {token}"},
        json={"request_id": request_id, "csrf_token": "bad", "approve": True},
    )
    assert bad.status_code == 403


async def test_external_mcp_requires_audience(client, setup_test_db):
    from backend.core.auth import create_access_token

    async with TestSessionLocal() as db:
        db.add(User(username="admin-aud", hashed_password="x", role="admin"))
        await db.commit()

    token = create_access_token({"sub": "admin-aud"})
    res = await client.post(
        "/api/settings/auth",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "password_login_enabled": True,
            "oidc": {
                "enabled": False,
                "issuer_url": "",
                "client_id": "",
                "scopes": ["openid", "profile", "email"],
                "auto_discover": True,
                "pkce_s256": True,
                "disable_password_login": False,
                "username_claim": "preferred_username",
                "email_claim": "email",
                "name_claim": "name",
            },
            "mcp_oauth": {
                "internal_enabled": False,
                "allow_dynamic_client_registration": False,
                "external_enabled": True,
                "external_issuer_url": "https://issuer.example",
                "external_audience": "",
                "external_jwks_url": "",
                "external_client_id": "",
                "external_auto_provision": False,
            },
        },
    )
    assert res.status_code == 400


async def test_disable_password_login_requires_oidc(client, setup_test_db):
    from backend.core.auth import create_access_token

    async with TestSessionLocal() as db:
        db.add(User(username="admin-lockout", hashed_password="x", role="admin"))
        await db.commit()

    token = create_access_token({"sub": "admin-lockout"})
    res = await client.post(
        "/api/settings/auth",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "password_login_enabled": True,
            "oidc": {
                "enabled": False,
                "issuer_url": "",
                "client_id": "",
                "scopes": ["openid", "profile", "email"],
                "auto_discover": True,
                "pkce_s256": True,
                "disable_password_login": True,
                "username_claim": "preferred_username",
                "email_claim": "email",
                "name_claim": "name",
            },
            "mcp_oauth": {
                "internal_enabled": False,
                "allow_dynamic_client_registration": False,
                "external_enabled": False,
                "external_issuer_url": "",
                "external_audience": "",
                "external_jwks_url": "",
                "external_client_id": "",
                "external_auto_provision": False,
            },
        },
    )
    assert res.status_code == 400


async def test_authorization_code_single_use(client, setup_test_db):
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db,
            auth_settings=normalize_auth_settings(
                {"mcp_oauth": {"internal_enabled": True, "allow_dynamic_client_registration": True}}
            ),
        )
        db.add(User(username="admin4", hashed_password="x", role="admin"))
        await db.commit()
    reg = await client.post(
        "/oauth/register",
        json={
            "client_name": "T",
            "redirect_uris": ["http://127.0.0.1/cb"],
            "token_endpoint_auth_method": "none",
        },
    )
    client_id = reg.json()["client_id"]
    from backend.core.auth import create_access_token

    user_token = create_access_token({"sub": "admin4"})
    verifier = "verifier-123456789012345678901234567890"
    challenge = pkce_s256(verifier)
    pr = await client.get("/.well-known/oauth-protected-resource")
    authorize = await client.get(
        "/oauth/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": "http://127.0.0.1/cb",
            "state": "s",
            "scope": "mcp:read",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "resource": pr.json()["resource"],
        },
        headers={"Authorization": f"Bearer {user_token}"},
        follow_redirects=False,
    )
    request_id = parse_qs(urlparse(authorize.headers["location"]).query)["request_id"][0]
    pending = await client.get(
        f"/api/oauth/authorize/pending/{request_id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    decision = await client.post(
        "/api/oauth/authorize/decision",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "request_id": request_id,
            "csrf_token": pending.json()["csrf_token"],
            "approve": True,
        },
    )
    code = parse_qs(urlparse(decision.json()["redirect_to"]).query)["code"][0]
    body = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": "http://127.0.0.1/cb",
        "client_id": client_id,
        "code_verifier": verifier,
        "resource": pr.json()["resource"],
    }
    ok = await client.post("/oauth/token", data=body)
    assert ok.status_code == 200
    replay = await client.post("/oauth/token", data=body)
    assert replay.status_code == 400


async def _seed_internal_oauth(db) -> None:
    await seed_server_settings(
        db,
        auth_settings=normalize_auth_settings(
            {"mcp_oauth": {"internal_enabled": True, "allow_dynamic_client_registration": True}}
        ),
        mcp_settings={
            "enabled": True,
            "features": {
                "read_adventures": True,
                "read_sessions": True,
                "edit_adventures": False,
                "generate_adventures": False,
                "generate_media": False,
                "diagnostics": True,
            },
            "allow_destructive": False,
            "allow_cross_user_access": False,
        },
    )
    db.add(User(username="consent-user", hashed_password="x", role="admin"))
    db.add(User(username="other-user", hashed_password="x", role="user"))
    await db.commit()


async def _register_client(client) -> str:
    reg = await client.post(
        "/oauth/register",
        json={
            "client_name": "Browser Client",
            "redirect_uris": ["http://127.0.0.1/cb"],
            "token_endpoint_auth_method": "none",
        },
    )
    assert reg.status_code == 200
    return reg.json()["client_id"]


def _authorize_params(client_id: str, challenge: str) -> dict:
    return {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": "http://127.0.0.1/cb",
        "state": "s",
        "scope": "mcp:read",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }


async def test_authorize_without_bearer_binds_consent_to_current_user(client, setup_test_db):
    """A browser navigation has no Bearer header; the SPA binds the pending request."""
    async with TestSessionLocal() as db:
        await _seed_internal_oauth(db)
    client_id = await _register_client(client)
    verifier = "verifier-123456789012345678901234567890"
    params = _authorize_params(client_id, pkce_s256(verifier))

    # 1. Browser navigation without an Authorization header still reaches consent.
    authorize = await client.get("/oauth/authorize", params=params, follow_redirects=False)
    assert authorize.status_code == 302
    consent = urlparse(authorize.headers["location"])
    assert consent.path == "/oauth/consent"
    request_id = parse_qs(consent.query)["request_id"][0]

    # 2. The consent data endpoint requires the app token and binds the request.
    unauthenticated = await client.get(f"/api/oauth/authorize/pending/{request_id}")
    assert unauthenticated.status_code == 401

    from backend.core.auth import create_access_token

    owner_token = create_access_token({"sub": "consent-user"})
    other_token = create_access_token({"sub": "other-user"})
    pending = await client.get(
        f"/api/oauth/authorize/pending/{request_id}",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert pending.status_code == 200

    # 3. Another account cannot approve a request bound to someone else.
    forbidden = await client.get(
        f"/api/oauth/authorize/pending/{request_id}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert forbidden.status_code == 404

    # 4. A different browser session without the app token is redirected to login.
    from httpx import ASGITransport
    from httpx import AsyncClient as HttpxClient

    from backend.main import app

    async with HttpxClient(transport=ASGITransport(app=app), base_url="http://test") as other:
        other_pending = await other.get(f"/api/oauth/authorize/pending/{request_id}")
        assert other_pending.status_code == 401

    decision = await client.post(
        "/api/oauth/authorize/decision",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "request_id": request_id,
            "csrf_token": pending.json()["csrf_token"],
            "approve": True,
        },
    )
    assert decision.status_code == 200
    assert "code=" in decision.json()["redirect_to"]


async def test_oidc_exchange_is_bound_to_starting_browser(client, setup_test_db, monkeypatch):
    async with TestSessionLocal() as db:
        priv, jwks = await _enable_oidc(db, auto_approve_users=True)

    class FakeClient(_FakeAsyncClient):
        pass

    FakeClient.jwks = jwks
    FakeClient.priv = priv
    FakeClient.nonce = None

    from backend.api.routes import oauth_api

    monkeypatch.setattr(oauth_api.httpx, "AsyncClient", lambda *a, **k: FakeClient())

    login = await client.get("/api/auth/oidc/login?redirect=/play", follow_redirects=False)
    assert login.status_code == 302
    assert "tw_oidc_login" in client.cookies
    state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]
    async with TestSessionLocal() as db:
        from backend.models.oauth_session import ExternalAuthState

        st = (
            (await db.execute(__import__("sqlalchemy").select(ExternalAuthState))).scalars().first()
        )
        FakeClient.nonce = st.nonce
    callback = await client.get(
        f"/api/auth/oidc/callback?code=abc&state={state}", follow_redirects=False
    )
    assert callback.status_code == 302
    code = parse_qs(urlparse(callback.headers["location"]).query)["oidc_code"][0]

    # A different browser (no cookie) cannot redeem the code.
    browser_cookie = client.cookies.get("tw_oidc_login")
    client.cookies.clear()
    stolen = await client.post("/api/auth/oidc/exchange", json={"code": code})
    assert stolen.status_code == 400
    client.cookies.set("tw_oidc_login", browser_cookie, path="/api/auth/oidc")

    exchange = await client.post("/api/auth/oidc/exchange", json={"code": code})
    assert exchange.status_code == 200
    assert "access_token" in exchange.json()

    replay = await client.post("/api/auth/oidc/exchange", json={"code": code})
    assert replay.status_code == 400


@pytest.mark.parametrize(
    "value",
    [
        "/\t/evil.example",
        "/\\evil.example",
        "/%09/evil.example",
        "/%2F/evil.example",
        "/%5Cevil.example",
        "//evil.example",
        "https://evil.example",
        "/\n/evil.example",
    ],
)
async def test_is_safe_redirect_path_rejects_obfuscated_hosts(value):
    from backend.api.routes.oauth_api.common import is_safe_redirect_path

    assert is_safe_redirect_path(value) == "/"


async def test_is_safe_redirect_path_allows_relative_paths():
    from backend.api.routes.oauth_api.common import is_safe_redirect_path

    assert is_safe_redirect_path("/play?x=1#frag") == "/play?x=1#frag"
    assert is_safe_redirect_path(None) == "/"


@pytest.mark.parametrize(
    ("uri", "expected"),
    [
        ("https://selfhosted.lan/cb", True),
        ("https://192.168.1.10/cb", True),
        ("http://localhost/cb", True),
        ("cursor://anysphere.cursor-mcp/oauth/callback", True),
        ("vscode://example/callback", True),
        ("io.github.jschm42.taleweaver:/oauth/callback", True),
        ("io.github.jschm42.taleweaver://oauth/callback", True),
        ("javascript:alert(1)", False),
        ("data:text/html,evil", False),
        ("https://example.com/cb#frag", False),
        ("http://example.com/cb", False),
    ],
)
async def test_valid_redirect_uri_supports_native_and_private_clients(uri, expected):
    from backend.api.routes.oauth_api.common import _valid_redirect_uri

    assert _valid_redirect_uri(uri) is expected


async def test_public_json_rejects_non_public_urls():
    from backend.core.oauth_common import fetch_public_json

    for url in ("http://example.com/x", "https://localhost/x", "https://127.0.0.1/x"):
        with pytest.raises(ValueError):
            await fetch_public_json(url)


async def test_build_url_appends_before_fragment():
    from backend.core.oauth_common import build_url

    assert build_url("/play?x=1#frag", {"code": "c"}) == "/play?x=1&code=c#frag"
    assert build_url("/play#frag", {"code": "c"}) == "/play?code=c#frag"


async def test_streamed_json_response_enforces_byte_cap():
    from backend.core.oauth_common import _read_json_response

    class BigResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        async def aiter_bytes(self):
            yield b'{"value": "'
            yield b"x" * 64
            yield b'"}'

    with pytest.raises(ValueError):
        await _read_json_response(BigResponse(), url="https://example.com", max_bytes=32)
