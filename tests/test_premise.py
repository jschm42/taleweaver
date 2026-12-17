"""Premise: the setting frame the Game Master gets instead of the plot or the story text."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from sqlalchemy import select

from backend.engine.adventures import premise
from backend.engine.adventures.adventure_exporter import AdventureExporter
from backend.engine.adventures.premise import (
    chapter_outline,
    clean_premise,
    estimate_tokens,
    manifest_premise,
    store_generated_premise,
)
from backend.engine.world.world_generator import WorldGenerator
from backend.models.adventure_template import PREMISE_MAX_LENGTH, AdventureTemplate
from tests.test_content_rating import _make_adz_bytes, _minimal_adv_manifest

# The conftest stubs ``generate_premise`` for every test; keep the real one for its own test.
REAL_GENERATE = premise.generate_premise

PREMISE = "A rainy lighthouse town; {hero} must find out who sinks the fishing boats."


async def _import_adz(auth_client, manifest: dict[str, Any], title: str) -> str:
    res = await auth_client.post(
        "/api/adventures/import/adz",
        files={"file": ("gm.adz", _make_adz_bytes(manifest), "application/zip")},
    )
    assert res.status_code == 200
    templates = (await auth_client.get("/api/adventures/templates")).json()
    return next(t for t in templates if t["title"] == title)["template_id"]


def test_estimate_tokens():
    # Act / Assert
    assert estimate_tokens("") == 0
    assert estimate_tokens("abc") == 1
    assert estimate_tokens("a" * 400) == 100


def test_clean_removes_fences_and_label_and_cuts_at_a_boundary():
    # Arrange
    fenced = "```text\nPremise: A quiet harbour town.\n```"
    long_text = "The harbour smells of tar. " * 200

    # Act
    cleaned = clean_premise(fenced)
    cut = clean_premise(long_text)

    # Assert
    assert cleaned == "A quiet harbour town."
    assert len(cut) <= PREMISE_MAX_LENGTH
    assert cut.endswith("tar.")


def test_manifest_premise_reads_the_adventure_block_first():
    # Act / Assert
    assert manifest_premise({"premise": "  A  "}, {"premise": "B"}) == "A"
    assert manifest_premise({}, {"premise": "B"}) == "B"
    assert manifest_premise(None, {}) == ""


def test_chapter_outline_lists_titles_in_order_without_secrets():
    # Arrange
    sequences = [
        {"id": "S2", "order": 2, "title": "The Wreck", "gm_brief": "The mayor did it."},
        {"id": "S1", "order": 1, "title": "Arrival"},
    ]

    # Act
    outline = chapter_outline(sequences)

    # Assert
    assert outline == "- Arrival\n- The Wreck"
    assert "mayor" not in outline


async def test_generate_uses_plot_and_chapters_never_the_story_text(monkeypatch):
    # Arrange
    seen: dict[str, str] = {}

    class FakeLLM:
        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            pass

        async def aexecute_simple_task(self, system_prompt: str, user_prompt: str, model: str):
            seen.update(system=system_prompt, user=user_prompt, model=model)
            return "Premise: A harbour town."

    monkeypatch.setattr(premise, "GameMasterLLM", FakeLLM)
    user = SimpleNamespace(llm_settings={"small_model": "tiny"})

    # Act
    result = await REAL_GENERATE(
        user,
        title="Lighthouse",
        plot="The mayor sinks the boats.",
        sequences=[{"id": "S1", "order": 1, "title": "Arrival"}],
        language="German",
    )

    # Assert
    assert result == "A harbour town."
    assert "German" in seen["system"]
    assert "EXCLUDE" in seen["system"]
    assert "The mayor sinks the boats." in seen["user"]
    assert "- Arrival" in seen["user"]
    assert seen["model"] == "tiny"


async def test_store_swallows_generation_errors(monkeypatch, db_session):
    # Arrange
    async def _fail(*_args: Any, **_kwargs: Any) -> str:
        raise RuntimeError("no key")

    monkeypatch.setattr(premise, "generate_premise", _fail)
    adventure = SimpleNamespace(
        id="adv", title="T", language="en", plot="Plot", sequences=[], premise=None
    )

    # Act
    result = await store_generated_premise(
        db_session,
        adventure,
        SimpleNamespace(personal_api_keys=None, api_key_policy_overrides=None),
    )

    # Assert
    assert result == ""
    assert adventure.premise is None


async def test_import_keeps_premise_and_export_round_trips(auth_client, db_session):
    # Arrange
    manifest = _minimal_adv_manifest(title="Premise Kept", origin_id="orig-premise-1")
    manifest["adventure"].update(original_prompt="The full story idea.", premise=PREMISE)

    # Act
    template_id = await _import_adz(auth_client, manifest, "Premise Kept")
    detail = (await auth_client.get(f"/api/adventures/{template_id}")).json()
    patched = await auth_client.patch(
        f"/api/adventures/{template_id}", json={"premise": "Edited premise."}
    )
    exported = await AdventureExporter.build_full_manifest(db_session, template_id)

    # Assert
    assert detail["premise"] == PREMISE
    assert patched.status_code == 200
    assert patched.json()["premise"] == "Edited premise."
    assert exported["adventure"]["premise"] == "Edited premise."
    assert "gm_summary" not in exported["adventure"]


async def test_import_without_premise_drafts_one_from_the_plot(auth_client, monkeypatch):
    # Arrange
    seen: dict[str, Any] = {}

    async def _fake(*_args: Any, **kwargs: Any) -> str:
        seen.update(kwargs)
        return "Drafted premise"

    monkeypatch.setattr("backend.engine.adventures.premise.generate_premise", _fake)
    manifest = _minimal_adv_manifest(title="Premise Made", origin_id="orig-premise-2")
    manifest["adventure"]["original_prompt"] = "SECRET STORY TEXT"

    # Act
    template_id = await _import_adz(auth_client, manifest, "Premise Made")
    detail = (await auth_client.get(f"/api/adventures/{template_id}")).json()

    # Assert
    assert detail["premise"] == "Drafted premise"
    assert seen["plot"] == "Solve the mystery."
    assert "SECRET STORY TEXT" not in str(seen)


async def test_manifest_reapply_keeps_an_edited_premise_without_one(auth_client, db_session):
    # Arrange
    manifest = _minimal_adv_manifest(title="Premise Reset", origin_id="orig-premise-3")
    template_id = await _import_adz(auth_client, manifest, "Premise Reset")
    await auth_client.patch(f"/api/adventures/{template_id}", json={"premise": "Edited."})

    # Act
    await WorldGenerator.apply_manifest(db_session, template_id, manifest)
    db_session.expire_all()
    stored = (
        await db_session.execute(
            select(AdventureTemplate).where(AdventureTemplate.id == template_id)
        )
    ).scalar_one()

    # Assert
    assert stored.premise == "Edited."


async def test_generate_endpoint_returns_a_draft_from_the_plot(auth_client, monkeypatch):
    # Arrange
    seen: dict[str, Any] = {}

    async def _fake(*_args: Any, **kwargs: Any) -> str:
        seen.update(kwargs)
        return "Short premise"

    monkeypatch.setattr("backend.engine.adventures.premise.generate_premise", _fake)
    manifest = _minimal_adv_manifest(title="Premise Draft", origin_id="orig-premise-4")
    template_id = await _import_adz(auth_client, manifest, "Premise Draft")
    url = f"/api/adventures/{template_id}/generate-premise"

    # Act
    ok = await auth_client.post(url, json={"plot": "An unsaved plot."})
    empty = await auth_client.post(url, json={"plot": "   "})

    # Assert
    assert ok.status_code == 200
    assert ok.json() == {"generated_text": "Short premise"}
    assert seen["plot"] == "An unsaved plot."
    assert empty.status_code == 400
