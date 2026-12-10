"""Tests for the author's content guidelines: field path, prompt injection and narration paths."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from backend.core.content_rules import (
    CONTENT_GUIDELINES_MAX_LENGTH,
    adventure_content_rules,
    content_rules_block,
    manifest_content_guidelines,
    normalize_content_guidelines,
)
from backend.engine.adventures.adventure_exporter import AdventureExporter
from backend.engine.blueprint import analyze_blueprint
from backend.engine.sessions.memory_manager import MemoryManager
from backend.engine.turn import script_llm
from backend.engine.world.dynamic_interlude_quote import _build_interlude_prompts
from backend.engine.world.world_schemas import WorldManifesto
from tests.test_content_rating import _make_adz_bytes, _minimal_adv_manifest

GUIDELINES = "No blood. Defeated opponents flee instead of dying."


def test_normalize_trims_clips_and_drops_empty_text():
    # Arrange
    long_text = "x" * (CONTENT_GUIDELINES_MAX_LENGTH + 50)

    # Act / Assert
    assert normalize_content_guidelines(None) is None
    assert normalize_content_guidelines("   ") is None
    assert normalize_content_guidelines(f"  {GUIDELINES}  ") == GUIDELINES
    assert len(normalize_content_guidelines(long_text) or "") == CONTENT_GUIDELINES_MAX_LENGTH


def test_content_rules_block_combines_rating_and_guidelines():
    # Act
    both = content_rules_block(6, GUIDELINES)
    only_guidelines = content_rules_block(None, GUIDELINES)

    # Assert
    assert "CONTENT RATING (6+ / Children)" in both
    assert "AUTHOR CONTENT GUIDELINES" in both and GUIDELINES in both
    assert "CONTENT RATING" not in only_guidelines and GUIDELINES in only_guidelines
    assert content_rules_block(None, None) == ""
    assert adventure_content_rules(None) == ""
    adventure = SimpleNamespace(age_rating=12, content_guidelines=GUIDELINES)
    assert adventure_content_rules(adventure) == content_rules_block(12, GUIDELINES)


def test_static_gm_prompt_carries_guidelines():
    # Act
    prompt = MemoryManager.build_static_prompt(
        "World", age_rating=12, content_guidelines=GUIDELINES
    )

    # Assert
    assert "CONTENT RATING (12+ / Teens)" in prompt
    assert GUIDELINES in prompt


def test_blueprint_key_and_alias_reach_the_world_field():
    # Arrange
    def blueprint(key: str) -> str:
        return (
            "[World]\nlanguage: en\nage_rating: 6\n"
            f"{key}: {GUIDELINES}\nplot: A gentle quest.\n\n"
            "[Protagonist] Mia\nrole: Kid\n\n[Scene: GARDEN] Garden\nA sunny garden.\n"
        )

    for key in ("content_guidelines", "content_rules"):
        # Act
        parsed, _missing = analyze_blueprint(blueprint(key))

        # Assert
        assert not parsed.errors
        assert parsed.blocks[0].fields["content_guidelines"].value == GUIDELINES


def test_world_manifesto_and_manifest_reader_accept_guidelines():
    # Arrange
    payload: dict[str, Any] = {"adventure": {"content_guidelines": f" {GUIDELINES} "}}

    # Act
    field = WorldManifesto.model_fields["content_guidelines"]

    # Assert
    assert field.default is None
    assert manifest_content_guidelines(payload) == GUIDELINES
    assert manifest_content_guidelines({"content_guidelines": ""}) is None


def test_interlude_and_script_llm_prompts_get_the_rules(monkeypatch):
    # Arrange
    rules = content_rules_block(6, GUIDELINES)
    seen: dict[str, str] = {}

    class _FakeLlm:
        max_tokens = 100

        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            pass

        def execute_simple_task(self, system: str, *_args: Any, **_kwargs: Any) -> str:
            seen["system"] = system
            return "ok"

    monkeypatch.setattr(script_llm, "GameMasterLLM", _FakeLlm)
    user = SimpleNamespace(llm_settings={})

    # Act
    system_prompt, _user_prompt = _build_interlude_prompts(
        adventure_title="T",
        adventure_setting="S",
        adventure_tone="calm",
        origin_scene_name="Hall",
        exit_label="Door",
        zone_theme="cave",
        chosen_npc=None,
        language="English",
    )
    answer = script_llm.make_script_llm_asker(user, content_rules=rules)("Hi", "", "simple")

    # Assert: the interlude builder leaves rules to its caller, tw.llm appends them itself.
    assert GUIDELINES not in system_prompt
    assert answer == "ok"
    assert seen["system"].endswith(rules)


async def test_guidelines_survive_import_update_and_export(auth_client, db_session):
    # Arrange
    manifest = _minimal_adv_manifest(title="Gentle Garden", origin_id="orig-gentle", age_rating=6)
    manifest["adventure"]["content_guidelines"] = GUIDELINES

    # Act: import
    res = await auth_client.post(
        "/api/adventures/import/adz",
        files={"file": ("gentle.adz", _make_adz_bytes(manifest), "application/zip")},
    )
    assert res.status_code == 200
    templates = (await auth_client.get("/api/adventures/templates")).json()
    template_id = next(t for t in templates if t["title"] == "Gentle Garden")["template_id"]
    detail = (await auth_client.get(f"/api/adventures/{template_id}")).json()

    # Assert: import kept it
    assert detail["content_guidelines"] == GUIDELINES

    # Act: editor update, then clear
    updated = await auth_client.patch(
        f"/api/adventures/{template_id}", json={"content_guidelines": "  Only friendly ghosts.  "}
    )
    exported = await AdventureExporter.build_full_manifest(db_session, template_id)
    cleared = await auth_client.patch(
        f"/api/adventures/{template_id}", json={"content_guidelines": "   "}
    )

    # Assert
    assert updated.status_code == 200
    assert updated.json()["content_guidelines"] == "Only friendly ghosts."
    assert exported["adventure"]["content_guidelines"] == "Only friendly ghosts."
    assert cleared.json()["content_guidelines"] is None
