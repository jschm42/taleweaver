"""Tests for adventure age ratings, content warnings, admin policy, import gates, and GM guardrails."""

from __future__ import annotations

import io
import json
import zipfile
from typing import Any

import pytest

from backend.api.routes.adventures import library as library_routes
from backend.core.config import settings
from backend.core.content_rating import (
    AgeRatingPolicyError,
    age_rating_prompt_block,
    check_age_rating_allowed,
    is_age_rating_allowed,
    normalize_age_rating,
    normalize_content_warnings,
)
from backend.core.mcp_settings import generate_mcp_token
from backend.engine.adventures.adventure_exporter import AdventureExporter
from backend.engine.adventures.adventure_importer import AdventureTemplateImporter
from backend.engine.blueprint import analyze_blueprint
from backend.engine.sessions.memory_manager import MemoryManager
from backend.engine.world.world_schemas import WorldManifesto
from backend.models.mcp_token import McpToken
from backend.models.user import User
from backend.services.adventure_library.catalog import LibraryService
from backend.services.adventure_library.models import AdventureLibrary, LibraryEntry
from tests.conftest import TestSessionLocal
from tests.server_settings_helpers import seed_server_settings

LIBRARY = "/api/adventures/library"
ADMIN_LIBRARY = "/api/settings/library"


def _minimal_adv_manifest(
    *,
    title: str = "Rated Adventure",
    origin_id: str = "origin-rated-1",
    age_rating: int | None = 12,
    content_warnings: list[str] | None = None,
) -> dict[str, Any]:
    adv: dict[str, Any] = {
        "origin_id": origin_id,
        "title": title,
        "teaser": "A rated test adventure.",
        "version": "1.0.0",
        "language": "en",
        "rule_enforcement_mode": "story",
        "plot": "Solve the mystery.",
        "rules": "Be clever.",
    }
    if age_rating is not None:
        adv["age_rating"] = age_rating
    if content_warnings is not None:
        adv["content_warnings"] = content_warnings
    return {
        "format": "TaleWeaver",
        "version": "1.6.0",
        "adventure": adv,
        "protagonist": {"name": "Alex", "role": "Detective", "hp": 30, "stamina": 50, "mana": 20},
        "scenes": [{"id": "START", "label": "Start Room", "description": "A quiet study."}],
        "exits": [],
        "npcs": [],
        "objects": [],
        "quests": [],
        "awards": [],
        "scripts": [],
    }


def _make_adz_bytes(manifest: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("adventure.adv", json.dumps(manifest))
    return buf.getvalue()


def test_content_rating_normalization_and_policy_checks():
    assert normalize_age_rating("PG-13", strict=True) == 12
    assert normalize_age_rating("16+", strict=True) == 16
    assert normalize_age_rating("unrated", strict=True) is None
    assert normalize_age_rating("bogus", strict=False) is None
    with pytest.raises(ValueError):
        normalize_age_rating("bogus", strict=True)
    with pytest.raises(ValueError):
        normalize_age_rating(True, strict=True)

    assert normalize_content_warnings("Mild Humor, horror, mild_humor", strict=True) == [
        "mild_humor",
        "horror",
    ]
    assert normalize_content_warnings(["horror", "unknown_tag"], strict=False) == ["horror"]
    with pytest.raises(ValueError):
        normalize_content_warnings(["unknown_tag"], strict=True)

    assert is_age_rating_allowed(12, max_age_rating=12, allow_unrated=False) is True
    assert is_age_rating_allowed(16, max_age_rating=12, allow_unrated=False) is False
    assert is_age_rating_allowed(None, max_age_rating=12, allow_unrated=False) is False
    assert is_age_rating_allowed(None, max_age_rating=12, allow_unrated=True) is True

    with pytest.raises(AgeRatingPolicyError):
        check_age_rating_allowed(16, max_age_rating=12, allow_unrated=False)

    assert "12+ / Teens" in age_rating_prompt_block(12)
    assert age_rating_prompt_block(None) == ""


async def test_admin_library_settings_round_trip_and_validation(auth_client):
    res_get = await auth_client.get(ADMIN_LIBRARY)
    assert res_get.status_code == 200
    assert res_get.json()["max_age_rating"] == 12
    assert res_get.json()["allow_unrated"] is False

    res_bad = await auth_client.put(
        ADMIN_LIBRARY,
        json={
            "builtin_enabled": True,
            "default_source_id": "official",
            "sources": [],
            "max_age_rating": 15,
            "allow_unrated": False,
        },
    )
    assert res_bad.status_code == 422

    res_put = await auth_client.put(
        ADMIN_LIBRARY,
        json={
            "builtin_enabled": True,
            "default_source_id": "official",
            "sources": [],
            "max_age_rating": 16,
            "allow_unrated": True,
        },
    )
    assert res_put.status_code == 200
    assert res_put.json()["max_age_rating"] == 16
    assert res_put.json()["allow_unrated"] is True


async def test_library_catalog_updates_and_install_enforce_age_rating(
    auth_client, db_session, monkeypatch
):
    monkeypatch.setattr(
        settings,
        "ADVENTURE_LIBRARY_URL",
        "https://raw.githubusercontent.com/jschm42/taleweaver-adventures/main",
    )
    entries = [
        LibraryEntry(
            id="id-12",
            slug="mild-tale",
            title="Mild Tale",
            version="1.2.0",
            age_rating=12,
            content_warnings=["mild_humor"],
            files=["adventure.adv"],
        ),
        LibraryEntry(
            id="id-16",
            slug="mature-horror",
            title="Mature Horror",
            version="1.0.0",
            age_rating=16,
            content_warnings=["horror"],
            files=["adventure.adv"],
        ),
        LibraryEntry(
            id="id-unrated",
            slug="old-unrated",
            title="Old Unrated",
            version="1.0.0",
            age_rating=None,
            files=["adventure.adv"],
        ),
    ]

    class StubService(LibraryService):
        def __init__(self, source):
            super().__init__(source=source)
            self.library = AdventureLibrary(schema=1, adventures=entries)

        async def get_library(self, *, force_refresh: bool = False) -> AdventureLibrary:
            return self.library

        def peek_library(self) -> AdventureLibrary:
            return self.library

        def is_stale(self) -> bool:
            return False

    monkeypatch.setattr(library_routes, "_make_service", StubService)

    # Default policy (max 12, allow_unrated=False) hides 16+ and unrated.
    cat_res = await auth_client.get(f"{LIBRARY}/catalog")
    assert cat_res.status_code == 200
    assert [item["entry"]["slug"] for item in cat_res.json()["items"]] == ["mild-tale"]

    # Direct install of 16+ or unrated entry is rejected with 403.
    res_16 = await auth_client.post(f"{LIBRARY}/install", json={"id": "id-16"})
    assert res_16.status_code == 403
    res_unrated = await auth_client.post(f"{LIBRARY}/install", json={"id": "id-unrated"})
    assert res_unrated.status_code == 403

    # Spoofed catalog entry (index says 12+, actual adventure.adv says 18+) is still blocked on import.
    spoof_manifest = _minimal_adv_manifest(title="Mild Tale", origin_id="id-12", age_rating=18)

    async def fake_fetch_files(entry, http_client=None, service=None):
        return {"adventure.adv": json.dumps(spoof_manifest).encode("utf-8")}

    monkeypatch.setattr(
        "backend.services.adventure_library.installer.fetch_files", fake_fetch_files
    )
    res_spoof = await auth_client.post(f"{LIBRARY}/install", json={"id": "id-12"})
    assert res_spoof.status_code == 403

    # Raising policy to 16+ with allow_unrated=True reveals all entries.
    await auth_client.put(
        ADMIN_LIBRARY,
        json={
            "builtin_enabled": True,
            "default_source_id": "official",
            "sources": [],
            "max_age_rating": 16,
            "allow_unrated": True,
        },
    )
    cat_open = await auth_client.get(f"{LIBRARY}/catalog")
    assert len(cat_open.json()["items"]) == 3


async def test_manual_imports_enforce_policy_and_round_trip(auth_client, db_session):
    blocked_adv = _minimal_adv_manifest(title="Too Mature", origin_id="orig-18", age_rating=18)
    res_adv_blocked = await auth_client.post(
        "/api/adventures/import/adv",
        files={
            "file": ("too_mature.adv", json.dumps(blocked_adv).encode("utf-8"), "application/json")
        },
    )
    assert res_adv_blocked.status_code == 403

    blocked_adz = _make_adz_bytes(_minimal_adv_manifest(title="Unrated ADZ", age_rating=None))
    res_adz_blocked = await auth_client.post(
        "/api/adventures/import/adz",
        files={"file": ("unrated.adz", blocked_adz, "application/zip")},
    )
    assert res_adz_blocked.status_code == 403

    allowed_manifest = _minimal_adv_manifest(
        title="PG13 Mystery",
        origin_id="orig-pg13",
        age_rating=12,
        content_warnings=["mild_horror", "mild_humor"],
    )
    allowed_adz = _make_adz_bytes(allowed_manifest)
    res_ok = await auth_client.post(
        "/api/adventures/import/adz",
        files={"file": ("pg13.adz", allowed_adz, "application/zip")},
    )
    assert res_ok.status_code == 200

    templates = (await auth_client.get("/api/adventures/templates")).json()
    tpl_row = next(t for t in templates if t["title"] == "PG13 Mystery")
    assert tpl_row["age_rating"] == 12
    assert tpl_row["content_warnings"] == ["mild_horror", "mild_humor"]

    exported = await AdventureExporter.build_full_manifest(db_session, tpl_row["template_id"])
    assert exported["adventure"]["age_rating"] == 12
    assert exported["adventure"]["content_warnings"] == ["mild_horror", "mild_humor"]

    # Export -> re-import preserves age_rating and content_warnings.
    ok_reimport = await AdventureTemplateImporter.import_adv_manifest(
        db_session,
        exported,
        owner_id=templates[0].get("owner_id") or tpl_row.get("owner_id"),
        overwrite=True,
    )
    assert ok_reimport is True


async def test_mcp_catalog_and_import_respect_age_rating_policy(client, monkeypatch):
    plain, prefix, digest = generate_mcp_token()
    async with TestSessionLocal() as db:
        await seed_server_settings(
            db,
            mcp_settings={
                "enabled": True,
                "features": {
                    "read_adventures": True,
                    "read_sessions": True,
                    "edit_adventures": True,
                    "generate_adventures": False,
                    "generate_media": False,
                    "diagnostics": True,
                },
                "allow_destructive": False,
                "allow_cross_user_access": False,
            },
            library_settings={"max_age_rating": 12, "allow_unrated": False, "sources": []},
        )
        user = User(username="mcp_rating_user", hashed_password="x", role="admin")
        db.add(user)
        await db.flush()
        db.add(McpToken(name="Tok", token_prefix=prefix, token_hash=digest, user_id=user.id))
        await db.commit()

    blocked_manifest = _minimal_adv_manifest(title="MCP 16+", origin_id="mcp-16", age_rating=16)
    res = await client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "import_adventure_manifest",
                "arguments": {"manifest": blocked_manifest},
            },
        },
        headers={"Authorization": f"Bearer {plain}"},
    )
    assert res.status_code == 200
    assert res.json()["result"]["isError"] is True
    assert "exceeds" in res.json()["result"]["content"][0]["text"]

    from backend.mcp import tools_library

    class McpStubService(LibraryService):
        def __init__(self, source):
            super().__init__(source=source)
            self.library = AdventureLibrary(
                schema=1,
                adventures=[
                    LibraryEntry(
                        id="mcp-12",
                        slug="mcp-ok",
                        title="MCP OK",
                        version="1.0.0",
                        age_rating=12,
                        files=["adventure.adv"],
                    ),
                    LibraryEntry(
                        id="mcp-16",
                        slug="mcp-mature",
                        title="MCP Mature",
                        version="1.0.0",
                        age_rating=16,
                        files=["adventure.adv"],
                    ),
                ],
            )

        async def get_library(self, *, force_refresh: bool = False) -> AdventureLibrary:
            return self.library

    monkeypatch.setattr(
        tools_library,
        "load_sources",
        lambda db: _fake_sources(McpStubService),
    )
    cat_res = await client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "list_library_catalog",
                "arguments": {"include_disk": False, "include_online": True},
            },
        },
        headers={"Authorization": f"Bearer {plain}"},
    )
    assert cat_res.status_code == 200
    cat_payload = json.loads(cat_res.json()["result"]["content"][0]["text"])
    assert [e["id"] for e in cat_payload["online_catalog"]] == ["mcp-12"]


async def _fake_sources(service_cls):
    from backend.services.adventure_library.sources import LibrarySettings, LibrarySource

    class _Sources:
        config = LibrarySettings(max_age_rating=12, allow_unrated=False)
        sources = [
            LibrarySource(
                id="official",
                name="Official",
                url="https://raw.githubusercontent.com/jschm42/taleweaver-adventures/main",
                kind="builtin",
            )
        ]

        def service(self, _source_id=""):
            return service_cls(self.sources[0])

    return _Sources()


def test_blueprint_world_schema_and_gm_prompt_include_age_rating():
    blueprint_text = (
        "[World]\n"
        "language: en\n"
        "age_rating: 12\n"
        "content_warnings: mild_humor, suggestive_themes\n"
        "plot: A sitcom crisis.\n"
        "rules: Keep it fun.\n\n"
        "[Protagonist] Jack\n"
        "role: Kid\n\n"
        "[Scene: KITCHEN] Kitchen\n"
        "A messy kitchen.\n"
    )
    parsed, _missing = analyze_blueprint(blueprint_text)
    assert not parsed.errors
    world_fields = parsed.blocks[0].fields
    assert world_fields["age_rating"].value == 12
    assert world_fields["content_warnings"].value == ["mild_humor", "suggestive_themes"]

    manifest = WorldManifesto.model_validate(
        {
            "protagonist": {
                "name": "Jack",
                "role": "Kid",
                "description": "Clever kid.",
                "goal": "Fix sink.",
                "character": "Bright.",
                "appearance": "boy in red sneakers",
                "hp": 60,
                "stamina": 60,
                "mana": 20,
                "starting_equipment": {},
            },
            "teaser": "Fix the sink before dinner.",
            "cover_appearance": "messy kitchen",
            "language": "en",
            "age_rating": "12+",
            "content_warnings": ["mild_humor"],
            "plot": "Fix everything.",
            "rules": "PG-13.",
            "scenes": [{"id": "KITCHEN", "name": "Kitchen", "description": "Wet floor."}],
            "exits": [],
            "npcs": [],
            "objects": [],
            "sequences": [
                {
                    "id": "SEQ_1",
                    "order": 1,
                    "title": "Start",
                    "description": "Begin.",
                    "walkthrough": "Go.",
                    "end_condition": "Done.",
                }
            ],
            "quests": [],
            "awards": [],
            "scripts": [],
        }
    )
    assert manifest.age_rating == 12
    assert manifest.content_warnings == ["mild_humor"]

    static_prompt = MemoryManager.build_static_prompt("World", age_rating=12)
    assert "CONTENT RATING (12+ / Teens)" in static_prompt
