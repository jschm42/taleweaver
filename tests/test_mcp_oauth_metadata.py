"""Protected-resource metadata tests for internal, external and combined MCP OAuth.

An external-only setup (for example Keycloak) must still publish
``/.well-known/oauth-protected-resource`` so auto-discovering MCP clients can
find the authorization server, while the built-in authorization-server endpoints
stay gated on ``internal_enabled``.
"""

import pytest

from backend.core.auth_settings import normalize_auth_settings
from tests.conftest import TestSessionLocal
from tests.server_settings_helpers import seed_server_settings

pytestmark = pytest.mark.asyncio

PROTECTED_RESOURCE = "/.well-known/oauth-protected-resource"
INTERNAL_AS_PATHS = [
    "/.well-known/oauth-authorization-server",
    "/.well-known/openid-configuration",
    "/oauth/jwks",
    "/oauth/userinfo",
]
EXTERNAL_ISSUER = "https://keycloak.example/realms/taleweaver"


async def _seed(db, mcp_oauth: dict) -> None:
    await seed_server_settings(db, auth_settings=normalize_auth_settings({"mcp_oauth": mcp_oauth}))
    await db.commit()


async def test_protected_resource_for_external_only_setup(client, setup_test_db):
    async with TestSessionLocal() as db:
        await _seed(
            db,
            {
                "internal_enabled": False,
                "external_enabled": True,
                "external_issuer_url": EXTERNAL_ISSUER,
                "external_audience": "taleweaver-mcp",
            },
        )

    res = await client.get(PROTECTED_RESOURCE)
    assert res.status_code == 200
    body = res.json()
    assert body["resource"] == "http://test/mcp"
    assert body["authorization_servers"] == [EXTERNAL_ISSUER]
    # Only MCP scopes apply; the internal OIDC scopes are not offered by a foreign issuer.
    assert body["scopes_supported"] == ["mcp:read", "mcp:write"]
    assert body["bearer_methods_supported"] == ["header"]

    # The built-in authorization server itself stays disabled.
    for path in INTERNAL_AS_PATHS:
        assert (await client.get(path)).status_code == 404, path
    token = await client.post("/oauth/token", data={"grant_type": "authorization_code"})
    assert token.status_code == 404


async def test_protected_resource_lists_both_authorization_servers(client, setup_test_db):
    async with TestSessionLocal() as db:
        await _seed(
            db,
            {
                "internal_enabled": True,
                "external_enabled": True,
                "external_issuer_url": f"{EXTERNAL_ISSUER}/",
                "external_audience": "taleweaver-mcp",
            },
        )

    res = await client.get(PROTECTED_RESOURCE)
    assert res.status_code == 200
    body = res.json()
    # The external issuer is normalized (trailing slash removed).
    assert body["authorization_servers"] == ["http://test", EXTERNAL_ISSUER]
    assert body["scopes_supported"] == ["openid", "profile", "email", "mcp:read", "mcp:write"]


async def test_protected_resource_for_internal_only_setup(client, setup_test_db):
    async with TestSessionLocal() as db:
        await _seed(db, {"internal_enabled": True})

    res = await client.get(PROTECTED_RESOURCE)
    assert res.status_code == 200
    body = res.json()
    assert body["authorization_servers"] == ["http://test"]
    assert body["scopes_supported"] == ["openid", "profile", "email", "mcp:read", "mcp:write"]


async def test_protected_resource_is_hidden_without_oauth(client, setup_test_db):
    async with TestSessionLocal() as db:
        # External OAuth enabled but without an issuer must not advertise an empty server list.
        await _seed(db, {"internal_enabled": False, "external_enabled": True})

    res = await client.get(PROTECTED_RESOURCE)
    assert res.status_code == 404


async def test_external_setup_without_audience_is_not_advertised(client, setup_test_db):
    async with TestSessionLocal() as db:
        # /mcp rejects such tokens, so the metadata must not point clients at the issuer.
        await _seed(
            db,
            {
                "internal_enabled": False,
                "external_enabled": True,
                "external_issuer_url": EXTERNAL_ISSUER,
                "external_audience": "",
            },
        )

    assert (await client.get(PROTECTED_RESOURCE)).status_code == 404


async def test_external_issuer_matching_the_server_is_listed_once(client, setup_test_db):
    async with TestSessionLocal() as db:
        await _seed(
            db,
            {
                "internal_enabled": True,
                "external_enabled": True,
                # Same origin as the built-in issuer: it must not appear twice.
                "external_issuer_url": "http://test",
                "external_audience": "taleweaver-mcp",
            },
        )

    res = await client.get(PROTECTED_RESOURCE)
    assert res.status_code == 200
    assert res.json()["authorization_servers"] == ["http://test"]
