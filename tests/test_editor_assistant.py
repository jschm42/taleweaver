"""Integration tests for the editor assistant (answer, proposals, apply)."""

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend.main import app
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.world_entity import WorldEntity
from tests.conftest import TestSessionLocal
from tests.test_ai_fix_endpoint import _auth_headers, _seed_simple_adventure


@pytest.fixture
async def client():
    app.dependency_overrides.clear()
    from backend.core.database import get_db
    from tests.conftest import override_get_db

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


async def _seed_user_with_adventure(username: str) -> str:
    user = User(
        username=username,
        hashed_password="x",
        role="admin",
        llm_settings={"complex_model_provider": "openai", "complex_model": "gpt-4o"},
    )
    async with TestSessionLocal() as db:
        db.add(user)
        await db.commit()
        return await _seed_simple_adventure(db, owner=user)


def _patch_llm(monkeypatch, wrapper, captured: dict) -> None:
    class _FakeLLM:
        def __init__(self, *args, **kwargs):
            pass

        async def aexecute_complex_task(
            self, *, system_prompt, user_prompt, response_model, model, **kwargs
        ):
            captured["system_prompt"] = system_prompt
            captured["user_prompt"] = user_prompt
            captured["schema_keys"] = list(
                response_model.model_json_schema().get("properties", {}).keys()
            )
            if isinstance(wrapper, Exception):
                raise wrapper
            return response_model.model_validate(wrapper)

    from backend.api.routes.adventures.editing import ai_fix_llm

    monkeypatch.setattr(ai_fix_llm, "GameMasterLLM", _FakeLLM)


def _npc_proposal(title: str, description: str) -> dict:
    return {
        "title": title,
        "summary": "Rewrite the librarian's description.",
        "patches": [
            {
                "target_type": "npc",
                "target_id": "OLD_LIBRARIAN",
                "description": "Change the librarian's demeanour.",
                "field_updates": {"description": description},
            }
        ],
    }


async def test_suggest_returns_at_most_three_proposals(client, setup_test_db, monkeypatch):
    # Arrange
    tpl_id = await _seed_user_with_adventure("wb_user_1")
    captured: dict = {}
    wrapper = {
        "answer": "Three moods to choose from.",
        "proposals": [_npc_proposal(f"Option {i}", f"Grumpy {i}.") for i in range(5)],
    }
    _patch_llm(monkeypatch, wrapper, captured)

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant",
        headers=_auth_headers("wb_user_1"),
        json={"message": "Make the librarian grumpier."},
    )

    # Assert
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["answer"] == "Three moods to choose from."
    assert [p["title"] for p in payload["proposals"]] == ["Option 0", "Option 1", "Option 2"]
    assert payload["error"] is None
    assert "Make the librarian grumpier." in captured["user_prompt"]
    assert "OLD_LIBRARIAN" in captured["user_prompt"]
    assert {"proposals", "answer"} <= set(captured["schema_keys"])


async def test_page_info_measures_both_context_levels_without_a_model(
    client, setup_test_db, monkeypatch
):
    # Arrange
    tpl_id = await _seed_user_with_adventure("wb_user_est")
    captured: dict = {}
    _patch_llm(monkeypatch, {"answer": "unused"}, captured)
    page = {"page": "npc", "target_type": "npc", "target_id": "OLD_LIBRARIAN"}
    url = f"/api/adventures/{tpl_id}/editor/assistant/page-info"
    headers = _auth_headers("wb_user_est")

    # Act
    plain = await client.post(url, headers=headers, json={"page": page})
    typed = await client.post(
        url, headers=headers, json={"page": {**page, "values": {"goal": "x" * 4000}}}
    )

    # Assert
    assert plain.status_code == 200, plain.text
    before, after = plain.json()["tokens"], typed.json()["tokens"]
    assert before["page"] > 0 and before["adventure"] > 0
    assert after["page"] - before["page"] >= 1000
    assert captured == {}


async def test_page_info_is_only_for_the_owner(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure("wb_user_est_owner")
    async with TestSessionLocal() as db:
        db.add(User(username="wb_user_est_other", hashed_password="x", role="admin"))
        await db.commit()

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant/page-info",
        headers=_auth_headers("wb_user_est_other"),
        json={},
    )

    # Assert
    assert resp.status_code in (403, 404)


async def test_a_suggestion_is_answered_in_the_authors_language(client, setup_test_db, monkeypatch):
    # Arrange
    tpl_id = await _seed_user_with_adventure("wb_user_chip")
    prompts: list[str] = []
    for suggested in (False, True):
        captured: dict = {}
        _patch_llm(monkeypatch, {"answer": "ok"}, captured)

        # Act
        await client.post(
            f"/api/adventures/{tpl_id}/editor/assistant",
            headers=_auth_headers("wb_user_chip"),
            json={"message": "Furnish this room.", "suggested": suggested},
        )
        prompts.append(captured["user_prompt"])

    # Assert
    assert "English suggestions" not in prompts[0]
    assert "English suggestions" in prompts[1]


async def test_plain_answer_has_no_proposals(client, setup_test_db, monkeypatch):
    # Arrange
    tpl_id = await _seed_user_with_adventure("wb_user_2")
    _patch_llm(monkeypatch, {"answer": "  Two quests use it.  "}, {})

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant",
        headers=_auth_headers("wb_user_2"),
        json={"message": "Which quests use the safe?"},
    )

    # Assert
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["proposals"] == []
    assert payload["answer"] == "Two quests use it."
    assert payload["error"] is None


async def test_suggest_drops_disallowed_fields_and_reports_error(
    client, setup_test_db, monkeypatch
):
    # Arrange
    tpl_id = await _seed_user_with_adventure("wb_user_3")
    proposal = _npc_proposal("Bad", "x")
    proposal["patches"][0]["field_updates"] = {"hitpoints_secret": 99}
    _patch_llm(monkeypatch, {"proposals": [proposal]}, {})

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant",
        headers=_auth_headers("wb_user_3"),
        json={"message": "Buff the librarian."},
    )

    # Assert
    payload = resp.json()
    assert payload["proposals"] == []
    assert "npc.hitpoints_secret" in payload["error"]


async def test_suggest_llm_failure_returns_200_with_error(client, setup_test_db, monkeypatch):
    # Arrange
    tpl_id = await _seed_user_with_adventure("wb_user_4")
    _patch_llm(monkeypatch, RuntimeError("boom"), {})

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant",
        headers=_auth_headers("wb_user_4"),
        json={"message": "Make the librarian grumpier."},
    )

    # Assert
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["proposals"] == []
    assert payload["error"]


async def test_suggest_rejects_blank_message(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure("wb_user_5")

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant",
        headers=_auth_headers("wb_user_5"),
        json={"message": ""},
    )

    # Assert
    assert resp.status_code == 422


async def test_suggest_forbidden_for_non_owner(client, setup_test_db, monkeypatch):
    # Arrange
    tpl_id = await _seed_user_with_adventure("wb_owner")
    async with TestSessionLocal() as db:
        db.add(User(username="wb_intruder", hashed_password="x", role="user"))
        await db.commit()
    _patch_llm(monkeypatch, {"proposals": []}, {})

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant",
        headers=_auth_headers("wb_intruder"),
        json={"message": "Make the librarian grumpier."},
    )

    # Assert
    assert resp.status_code in (403, 404)


async def test_apply_updates_entities(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure("wb_user_6")
    proposal = _npc_proposal("Grumpy", "A scowling, impatient keeper.")
    proposal["patches"].append(
        {
            "target_type": "adventure",
            "target_id": None,
            "description": "Mention the mood in the teaser.",
            "field_updates": {"teaser": "Beware the grumpy librarian."},
        }
    )

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant/apply",
        headers=_auth_headers("wb_user_6"),
        json={"proposal": proposal},
    )

    # Assert
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["status"] == "applied"
    assert payload["applied_targets"] == ["npc:OLD_LIBRARIAN", "adventure:"]
    async with TestSessionLocal() as db:
        npc = (
            await db.execute(
                select(WorldEntity).where(
                    WorldEntity.template_id == tpl_id, WorldEntity.id == "OLD_LIBRARIAN"
                )
            )
        ).scalar_one_or_none()
        tpl = await db.get(AdventureTemplate, tpl_id)
    assert npc is not None and npc.description == "A scowling, impatient keeper."
    assert tpl is not None and tpl.teaser == "Beware the grumpy librarian."


async def test_apply_without_patches_is_no_op(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure("wb_user_7")

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant/apply",
        headers=_auth_headers("wb_user_7"),
        json={"proposal": {"title": "Empty", "summary": "Nothing.", "patches": []}},
    )

    # Assert
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "no_op"


async def test_page_values_and_history_reach_the_prompt(client, setup_test_db, monkeypatch):
    # Arrange
    tpl_id = await _seed_user_with_adventure("wb_user_8")
    captured: dict = {}
    _patch_llm(monkeypatch, {"answer": "Fine."}, captured)
    body = {
        "message": "Is this text good?",
        "history": [
            {"role": "user", "text": "Keep everyone polite."},
            {"role": "assistant", "text": "Understood."},
        ],
        "history_summary": "The author likes short texts.",
        "page": {
            "page": "npc",
            "target_type": "npc",
            "target_id": "OLD_LIBRARIAN",
            "values": {"name": "Old Librarian", "description": "Typed but not saved."},
        },
    }

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant",
        headers=_auth_headers("wb_user_8"),
        json=body,
    )

    # Assert
    assert resp.status_code == 200, resp.text
    prompt = captured["user_prompt"]
    assert "Typed but not saved." in prompt.split("UNSAVED INPUT")[1]
    assert "Author: Keep everyone polite." in prompt
    assert "The author likes short texts." in prompt
    assert resp.json()["history_summary"] == "The author likes short texts."


async def test_oversized_page_values_are_rejected(client, setup_test_db):
    # Arrange
    tpl_id = await _seed_user_with_adventure("wb_user_9")

    # Act
    resp = await client.post(
        f"/api/adventures/{tpl_id}/editor/assistant",
        headers=_auth_headers("wb_user_9"),
        json={"message": "Hi", "page": {"page": "npc", "values": {"plot": "x" * 70000}}},
    )

    # Assert
    assert resp.status_code == 422
