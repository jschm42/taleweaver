"""GM summary: the condensed story text the Game Master gets as WORLD CONTEXT."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from sqlalchemy import select

from backend.engine.adventures import gm_summary
from backend.engine.adventures.adventure_exporter import AdventureExporter
from backend.engine.adventures.gm_summary import (
    GM_SUMMARY_TARGET_CHARS,
    clean_gm_summary,
    estimate_tokens,
    manifest_gm_summary,
    manifest_use_gm_summary,
    store_generated_gm_summary,
    world_context_for_adventure,
)
from backend.engine.sessions.memory_manager import MemoryManager
from backend.engine.world.world_generator import WorldGenerator
from backend.models.adventure_template import AdventureTemplate
from tests.test_content_rating import _make_adz_bytes, _minimal_adv_manifest

# The conftest stubs ``generate_gm_summary`` for every test; keep the real one for its own test.
REAL_GENERATE = gm_summary.generate_gm_summary

LONG_STORY = "The lighthouse keeper hides the smuggler's ledger. " * 400
SUMMARY = "Keeper Mara secretly works for the smugglers; the ledger is in the lamp room."


def _adventure(**fields: Any) -> SimpleNamespace:
    base = {"original_prompt": LONG_STORY, "gm_summary": SUMMARY, "use_gm_summary": True}
    return SimpleNamespace(**{**base, **fields})


async def _import_adz(auth_client, manifest: dict[str, Any], title: str) -> str:
    res = await auth_client.post(
        "/api/adventures/import/adz",
        files={"file": ("gm.adz", _make_adz_bytes(manifest), "application/zip")},
    )
    assert res.status_code == 200
    templates = (await auth_client.get("/api/adventures/templates")).json()
    return next(t for t in templates if t["title"] == title)["template_id"]


def test_world_context_prefers_the_summary_when_enabled():
    # Act
    context = world_context_for_adventure(_adventure())

    # Assert
    assert context == SUMMARY


def test_world_context_falls_back_to_the_full_text():
    # Arrange
    without_summary = _adventure(gm_summary=None)
    switched_off = _adventure(use_gm_summary=False)
    legacy = SimpleNamespace(original_prompt="Old story")

    # Act / Assert
    assert world_context_for_adventure(without_summary) == LONG_STORY
    assert world_context_for_adventure(switched_off) == LONG_STORY
    assert world_context_for_adventure(legacy) == "Old story"


def test_static_prompt_with_summary_is_much_smaller():
    # Act
    full_prompt = MemoryManager.build_static_prompt(
        world_context_for_adventure(_adventure(use_gm_summary=False))
    )
    short_prompt = MemoryManager.build_static_prompt(world_context_for_adventure(_adventure()))

    # Assert
    assert SUMMARY in short_prompt
    assert LONG_STORY.strip() not in short_prompt
    assert estimate_tokens(full_prompt) - estimate_tokens(short_prompt) > 4000


def test_estimate_tokens():
    # Act / Assert
    assert estimate_tokens("") == 0
    assert estimate_tokens("   ") == 0
    assert estimate_tokens("abc") == 1
    assert estimate_tokens("a" * 400) == 100


def test_clean_removes_fences_and_label_and_cuts_at_a_boundary():
    # Arrange
    fenced = "```text\nGM summary: The mayor is the thief.\n```"
    long_text = "One clue is hidden in the well. " * 200

    # Act
    cleaned = clean_gm_summary(fenced)
    cut = clean_gm_summary(long_text)

    # Assert
    assert cleaned == "The mayor is the thief."
    assert len(cut) <= GM_SUMMARY_TARGET_CHARS
    assert cut.endswith("well.")


def test_manifest_helpers_read_the_adventure_block_first():
    # Act / Assert
    assert manifest_use_gm_summary({}, {}) is True
    assert manifest_use_gm_summary({"use_gm_summary": False}, {"use_gm_summary": True}) is False
    assert manifest_use_gm_summary({}, {"use_gm_summary": False}) is False
    assert manifest_gm_summary({"gm_summary": "  A  "}, {"gm_summary": "B"}) == "A"
    assert manifest_gm_summary(None, {}) == ""


async def test_generate_passes_title_language_and_story(monkeypatch):
    # Arrange
    seen: dict[str, str] = {}

    class FakeLLM:
        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            pass

        async def aexecute_simple_task(self, system_prompt: str, user_prompt: str, model: str):
            seen.update(system=system_prompt, user=user_prompt, model=model)
            return "Summary: The keeper lies."

    monkeypatch.setattr(gm_summary, "GameMasterLLM", FakeLLM)
    user = SimpleNamespace(llm_settings={"small_model": "tiny"})

    # Act
    result = await REAL_GENERATE(
        user, title="Lighthouse", original_prompt="Long story", language="German"
    )

    # Assert
    assert result == "The keeper lies."
    assert "German" in seen["system"]
    assert "Lighthouse" in seen["user"]
    assert "Long story" in seen["user"]
    assert seen["model"] == "tiny"


async def test_store_swallows_generation_errors(monkeypatch, db_session):
    # Arrange
    async def _fail(*_args: Any, **_kwargs: Any) -> str:
        raise RuntimeError("no key")

    monkeypatch.setattr(gm_summary, "generate_gm_summary", _fail)
    adventure = SimpleNamespace(
        id="adv", title="T", language="en", original_prompt="Story", gm_summary=None
    )

    # Act
    result = await store_generated_gm_summary(
        db_session,
        adventure,
        SimpleNamespace(personal_api_keys=None, api_key_policy_overrides=None),
    )

    # Assert
    assert result == ""
    assert adventure.gm_summary is None


async def test_import_keeps_summary_and_switch_and_export_round_trips(auth_client, db_session):
    # Arrange
    manifest = _minimal_adv_manifest(title="Summary Kept", origin_id="orig-gm-1")
    manifest["adventure"].update(
        original_prompt=LONG_STORY, gm_summary=SUMMARY, use_gm_summary=False
    )

    # Act
    template_id = await _import_adz(auth_client, manifest, "Summary Kept")
    detail = (await auth_client.get(f"/api/adventures/{template_id}")).json()
    patched = await auth_client.patch(
        f"/api/adventures/{template_id}",
        json={"gm_summary": "Edited summary.", "use_gm_summary": True},
    )
    exported = await AdventureExporter.build_full_manifest(db_session, template_id)

    # Assert
    assert detail["gm_summary"] == SUMMARY
    assert detail["use_gm_summary"] is False
    assert patched.status_code == 200
    assert patched.json()["gm_summary"] == "Edited summary."
    assert exported["adventure"]["gm_summary"] == "Edited summary."
    assert exported["adventure"]["use_gm_summary"] is True


async def test_import_without_summary_generates_one(auth_client, monkeypatch):
    # Arrange
    async def _fake(*_args: Any, **_kwargs: Any) -> str:
        return "Condensed secret summary"

    monkeypatch.setattr("backend.engine.adventures.gm_summary.generate_gm_summary", _fake)
    manifest = _minimal_adv_manifest(title="Summary Made", origin_id="orig-gm-2")
    manifest["adventure"]["original_prompt"] = LONG_STORY

    # Act
    template_id = await _import_adz(auth_client, manifest, "Summary Made")
    detail = (await auth_client.get(f"/api/adventures/{template_id}")).json()

    # Assert
    assert detail["gm_summary"] == "Condensed secret summary"
    assert detail["use_gm_summary"] is True


async def test_manifest_reapply_keeps_an_edited_summary(auth_client, db_session):
    # Arrange
    manifest = _minimal_adv_manifest(title="Summary Reset", origin_id="orig-gm-3")
    manifest["adventure"].update(original_prompt="Story", gm_summary="Old summary")
    template_id = await _import_adz(auth_client, manifest, "Summary Reset")
    await auth_client.patch(f"/api/adventures/{template_id}", json={"gm_summary": "Edited."})

    # Act
    await WorldGenerator.apply_manifest(db_session, template_id, manifest)
    db_session.expire_all()
    stored = (
        await db_session.execute(
            select(AdventureTemplate).where(AdventureTemplate.id == template_id)
        )
    ).scalar_one()

    # Assert
    assert stored.gm_summary == "Edited."


async def test_generate_endpoint_returns_a_draft(auth_client, monkeypatch):
    # Arrange
    async def _fake(*_args: Any, **_kwargs: Any) -> str:
        return "Short summary"

    monkeypatch.setattr("backend.engine.adventures.gm_summary.generate_gm_summary", _fake)
    manifest = _minimal_adv_manifest(title="Summary Draft", origin_id="orig-gm-4")
    manifest["adventure"]["original_prompt"] = "Story"
    template_id = await _import_adz(auth_client, manifest, "Summary Draft")
    url = f"/api/adventures/{template_id}/generate-gm-summary"

    # Act
    ok = await auth_client.post(url, json={"original_prompt": "A long story."})
    empty = await auth_client.post(url, json={"original_prompt": "   "})

    # Assert
    assert ok.status_code == 200
    assert ok.json() == {"generated_text": "Short summary"}
    assert empty.status_code == 400
