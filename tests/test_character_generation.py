"""AI character sheets and ideas for library characters and editor hero presets."""

from unittest.mock import AsyncMock

import pytest

from backend.core.auth import create_access_token
from backend.engine.characters.sheet_generator import (
    CharacterDraftSchema,
    adventure_setting,
    build_character_prompt,
    build_idea_prompt,
    clean_idea,
    draft_to_sheet,
)
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from tests.conftest import TestSessionLocal

DRAFT = CharacterDraftSchema(
    name="Quill",
    role="Cat burglar",
    teaser="No lock keeps her out.",
    description="A thief from the drowned city.",
    goal="Pay off her debt.",
    character="Quick, mocking, loyal.",
    appearance="slim young woman, dark hood, lockpicks on belt",
    tags=["Thief", "night owl"],
    strength=8,
    dexterity=17,
    intelligence=12,
    wisdom=10,
    charisma=13,
    armor_class=12,
    hp=80,
    stamina=90,
    mana=0,
)


class _FakeLLM:
    """Stands in for GameMasterLLM; the tests set the two task mocks on the class."""

    aexecute_complex_task = AsyncMock()
    aexecute_simple_task = AsyncMock()

    def __init__(self, **_kwargs):
        pass


@pytest.fixture(autouse=True)
def _llm(monkeypatch):
    monkeypatch.setattr("backend.api.routes.character_generation_flow.GameMasterLLM", _FakeLLM)
    return _FakeLLM


def _headers(username: str) -> dict:
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


async def _seed() -> str:
    async with TestSessionLocal() as db:
        owner = User(username="gen_author", hashed_password="x", role="admin")
        stranger = User(username="gen_stranger", hashed_password="x", role="user")
        db.add_all([owner, stranger])
        await db.flush()
        template = AdventureTemplate(
            title="Drowned City",
            owner_id=owner.id,
            language="German",
            teaser="Canals and secrets.",
            plot="A heist against the canal guild.",
            character_selection={"mode": "choose", "known_tags": ["thief", "scholar"]},
        )
        db.add(template)
        await db.commit()
        return template.id


# --- prompts ----------------------------------------------------------------------------------


def test_character_prompt_carries_setting_name_and_tags():
    # Act
    prompt = build_character_prompt("a sly thief", "Quill", "Title: Drowned City", ["thief"])

    # Assert
    assert "ADVENTURE SETTING" in prompt
    assert "Drowned City" in prompt
    assert "Quill; keep it" in prompt
    assert "thief" in prompt.split("TAGS")[1]
    assert prompt.endswith("a sly thief")


def test_prompts_without_adventure_have_no_setting():
    # Act
    sheet_prompt = build_character_prompt("", "")
    idea_prompt = build_idea_prompt("")

    # Assert
    assert "ADVENTURE SETTING" not in sheet_prompt
    assert "Surprise me" in sheet_prompt
    assert "Invent an original" in idea_prompt


def test_adventure_setting_and_idea_cleanup():
    # Arrange
    adventure = AdventureTemplate(title="T", teaser="Short.", plot="Long plot.", rules="")

    # Act
    setting = adventure_setting(adventure)

    # Assert
    assert setting == "Title: T\nTeaser: Short.\nPlot: Long plot."
    assert clean_idea('"A fox."\n') == "A fox."


def test_draft_becomes_clean_sheet_fields():
    # Act
    sheet = draft_to_sheet(DRAFT)

    # Assert
    assert sheet["tags"] == ["thief", "night-owl"]
    assert sheet["dexterity"] == 17
    assert "id" not in sheet
    assert "profile_image" not in sheet
    assert "voice" not in sheet


def test_long_texts_are_cut_at_a_word():
    # Arrange
    draft = DRAFT.model_copy(update={"teaser": "word " * 50})

    # Act
    teaser = draft_to_sheet(draft)["teaser"]

    # Assert
    assert len(teaser) <= 160
    assert teaser.endswith("word\u2026")


@pytest.mark.asyncio
async def test_missing_model_setup_is_a_clear_error(client, monkeypatch):
    # Arrange
    await _seed()

    def _no_key(**_kwargs):
        raise ValueError("No API key configured for provider: openai")

    monkeypatch.setattr("backend.api.routes.character_generation_flow.GameMasterLLM", _no_key)

    # Act
    resp = await client.post(
        "/api/characters/generate/idea", json={}, headers=_headers("gen_stranger")
    )

    # Assert
    assert resp.status_code == 400
    assert "No language model" in resp.json()["detail"]


# --- endpoints --------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_library_generate_and_idea(client, monkeypatch):
    # Arrange
    await _seed()
    structured = AsyncMock(return_value=DRAFT)
    simple = AsyncMock(return_value='"A thief with a debt."')
    monkeypatch.setattr(_FakeLLM, "aexecute_complex_task", structured)
    monkeypatch.setattr(_FakeLLM, "aexecute_simple_task", simple)
    headers = _headers("gen_stranger")

    # Act
    sheet = await client.post(
        "/api/characters/generate/sheet", json={"prompt": "a thief"}, headers=headers
    )
    idea = await client.post("/api/characters/generate/idea", json={}, headers=headers)

    # Assert
    assert sheet.status_code == 200, sheet.text
    assert sheet.json()["name"] == "Quill"
    assert "ADVENTURE SETTING" not in structured.call_args.args[1]
    assert idea.json() == {"text": "A thief with a debt."}


@pytest.mark.asyncio
async def test_editor_generate_uses_the_setting_only_when_asked(client, monkeypatch):
    # Arrange
    template_id = await _seed()
    structured = AsyncMock(return_value=DRAFT)
    monkeypatch.setattr(_FakeLLM, "aexecute_complex_task", structured)
    url = f"/api/adventures/{template_id}/editor/heroes/generate"
    headers = _headers("gen_author")

    # Act
    with_setting = await client.post(url, json={"prompt": "a thief"}, headers=headers)
    with_prompt = structured.call_args.args
    without = await client.post(
        url, json={"prompt": "a thief", "use_setting": False}, headers=headers
    )
    without_prompt = structured.call_args.args

    # Assert
    assert with_setting.status_code == 200, with_setting.text
    assert without.status_code == 200
    assert "Drowned City" in with_prompt[1]
    assert "Drowned City" not in without_prompt[1]
    assert "thief, scholar" in without_prompt[1]
    assert "German" in with_prompt[0]


@pytest.mark.asyncio
async def test_editor_idea_and_owner_check(client, monkeypatch):
    # Arrange
    template_id = await _seed()
    simple = AsyncMock(return_value="An archivist who reads ciphers.")
    monkeypatch.setattr(_FakeLLM, "aexecute_simple_task", simple)
    url = f"/api/adventures/{template_id}/editor/heroes/idea"

    # Act
    own = await client.post(
        url, json={"prompt": "scholar", "name": "Ines"}, headers=_headers("gen_author")
    )
    foreign = await client.post(url, json={}, headers=_headers("gen_stranger"))

    # Assert
    assert own.json() == {"text": "An archivist who reads ciphers."}
    assert "Improve and enrich" in simple.call_args.kwargs["user_prompt"]
    assert "name is Ines; keep it" in simple.call_args.kwargs["user_prompt"]
    assert foreign.status_code == 404


@pytest.mark.asyncio
async def test_generation_failure_is_a_clean_error(client, monkeypatch):
    # Arrange
    await _seed()
    monkeypatch.setattr(
        _FakeLLM, "aexecute_complex_task", AsyncMock(side_effect=RuntimeError("boom"))
    )

    # Act
    resp = await client.post(
        "/api/characters/generate/sheet", json={}, headers=_headers("gen_stranger")
    )

    # Assert
    assert resp.status_code == 500
    assert resp.json()["detail"] == "Failed to generate the character."


# --- portrait prompt (library) ----------------------------------------------------------------


@pytest.mark.asyncio
async def test_portrait_prompt_from_sheet_improve_and_owner_check(client, monkeypatch):
    # Arrange
    await _seed()
    module = "backend.api.routes.user_character_portrait_prompt"
    monkeypatch.setattr(f"{module}.GameMasterLLM", _FakeLLM)
    monkeypatch.setattr(_FakeLLM, "aexecute_simple_task", AsyncMock(return_value='"portrait"'))
    enhance = AsyncMock(return_value="better prompt")
    monkeypatch.setattr(f"{module}.enhance_image_prompt", enhance)
    headers = _headers("gen_stranger")
    created = await client.post(
        "/api/characters",
        json={"sheet": {"name": "Quill", "role": "Thief", "appearance": "dark hood"}},
        headers=headers,
    )
    url = f"/api/characters/{created.json()['id']}/portrait/suggest-prompt"

    # Act
    fresh = await client.post(url, json={}, headers=headers)
    improved = await client.post(url, json={"prompt": "a thief"}, headers=headers)
    foreign = await client.post(url, json={}, headers=_headers("gen_author"))

    # Assert
    assert fresh.json() == {"prompt": "portrait"}
    user_prompt = _FakeLLM.aexecute_simple_task.call_args.kwargs["user_prompt"]
    assert "Quill" in user_prompt
    assert "dark hood" in user_prompt
    assert improved.json() == {"prompt": "better prompt"}
    assert enhance.call_args.kwargs["appearance"] == "dark hood"
    assert foreign.status_code == 404
