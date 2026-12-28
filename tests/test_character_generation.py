"""AI character sheets and ideas for library characters and editor hero presets."""

from unittest.mock import AsyncMock

import pytest

from backend.core.auth import create_access_token
from backend.engine.characters.field_generator import build_field_prompt, field_value
from backend.engine.characters.sheet_generator import (
    CharacterDraftSchema,
    adventure_setting,
    build_character_prompt,
    build_idea_prompt,
    clean_idea,
    draft_to_sheet,
)
from backend.engine.characters.sheet_parts import (
    CharacterCombatDraft,
    CharacterItemsDraft,
    carriable_items,
    items_to_sheet,
    wanted_parts,
)
from backend.engine.world.world_schemas import EquipmentSchema
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.world_entity import WorldEntity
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


# --- parts: profile, stats, items, combat ---------------------------------------------------


async def _seed_items(template_id: str) -> None:
    async with TestSessionLocal() as db:
        db.add_all(
            [
                WorldEntity(
                    id="DAGGER",
                    template_id=template_id,
                    entity_type="OBJECT",
                    description="",
                    current_scene_id="INVENTORY",
                    name="Dagger",
                    item_type="WEAPON",
                ),
                WorldEntity(
                    id="CLOAK",
                    template_id=template_id,
                    entity_type="OBJECT",
                    description="",
                    current_scene_id="INVENTORY",
                    name="Cloak",
                    item_type="WEARABLE",
                    wearable_slots=["Chest"],
                ),
                WorldEntity(
                    id="ROPE",
                    template_id=template_id,
                    entity_type="OBJECT",
                    description="",
                    current_scene_id="INVENTORY",
                    name="Rope",
                    item_type="CONSUMABLE",
                ),
                WorldEntity(
                    id="CROWN",
                    template_id=template_id,
                    entity_type="OBJECT",
                    description="",
                    current_scene_id="INVENTORY",
                    name="Crown",
                    item_type="KEY",
                    metadata_json={"quest_item": True},
                ),
                WorldEntity(
                    id="CHEST",
                    template_id=template_id,
                    entity_type="OBJECT",
                    description="",
                    current_scene_id="INVENTORY",
                    name="Chest",
                    item_type="CONTAINER",
                ),
            ]
        )
        await db.commit()


ITEMS = CharacterItemsDraft(
    starting_inventory=["ROPE", "INVENTED", "CROWN", "DAGGER"],
    starting_equipment=EquipmentSchema(MainHand="DAGGER", Chest="CLOAK", Head="ROPE"),
)
COMBAT = CharacterCombatDraft.model_validate(
    {
        "special_actions": [
            {
                "id": "BACKSTAB",
                "name": "Backstab",
                "description": "A stab.",
                "action_type": "ATTACK",
            }
        ],
        "talents": [{"id": "PICK_LOCKS", "name": "Pick Locks", "description": "Opens locks."}],
    }
)


def test_wanted_parts_keep_order_and_drop_what_the_caller_cannot_do():
    # Act / Assert
    assert wanted_parts(["combat", "profile"], ["profile", "stats", "combat"]) == [
        "profile",
        "combat",
    ]
    assert wanted_parts(["items"], ["profile", "stats"]) == ["profile", "stats"]


def test_items_keep_known_non_quest_ids_in_fitting_slots():
    # Arrange
    catalog = [
        {"id": "DAGGER", "name": "Dagger", "type": "WEAPON", "slots": [], "quest": False},
        {"id": "CLOAK", "name": "Cloak", "type": "WEARABLE", "slots": ["Chest"], "quest": False},
        {"id": "ROPE", "name": "Rope", "type": "CONSUMABLE", "slots": [], "quest": False},
        {"id": "CROWN", "name": "Crown", "type": "KEY", "slots": [], "quest": True},
    ]

    # Act
    sheet = items_to_sheet(ITEMS, catalog)

    # Assert
    assert sheet["starting_equipment"] == {"MainHand": "DAGGER", "Chest": "CLOAK"}
    assert sheet["starting_inventory"] == ["ROPE"]


def test_carriable_items_leave_containers_out():
    # Arrange
    objects = [
        WorldEntity(id="ROPE", name="Rope", item_type="CONSUMABLE", metadata_json={}),
        WorldEntity(id="CHEST", name="Chest", item_type="CONTAINER", metadata_json={}),
    ]

    # Act
    catalog = carriable_items(objects)

    # Assert
    assert [item["id"] for item in catalog] == ["ROPE"]


@pytest.mark.asyncio
async def test_editor_generates_only_the_requested_parts(client, monkeypatch):
    # Arrange
    template_id = await _seed()
    await _seed_items(template_id)
    structured = AsyncMock(side_effect=[DRAFT, ITEMS, COMBAT])
    monkeypatch.setattr(_FakeLLM, "aexecute_complex_task", structured)
    url = f"/api/adventures/{template_id}/editor/heroes/generate"
    body = {
        "prompt": "",
        "name": "Quill",
        "parts": ["stats", "items", "combat"],
        "sheet": {"name": "Quill", "role": "Thief"},
    }

    # Act
    response = await client.post(url, json=body, headers=_headers("gen_author"))

    # Assert
    assert response.status_code == 200, response.text
    sheet = response.json()
    assert sheet["dexterity"] == 17
    assert "role" not in sheet and "description" not in sheet
    assert sheet["starting_equipment"] == {"MainHand": "DAGGER", "Chest": "CLOAK"}
    assert sheet["starting_inventory"] == ["ROPE"]
    assert sheet["special_actions"][0]["id"] == "BACKSTAB"
    assert sheet["talents"][0]["id"] == "PICK_LOCKS"
    items_prompt = structured.call_args_list[1].args[1]
    assert "DAGGER: Dagger (WEAPON)" in items_prompt and "CHEST" not in items_prompt
    assert "Role: Thief" in structured.call_args_list[0].args[1]


@pytest.mark.asyncio
async def test_library_generation_makes_combat_skills_but_no_items(client, monkeypatch):
    # Arrange
    await _seed()
    structured = AsyncMock(side_effect=[DRAFT, COMBAT])
    monkeypatch.setattr(_FakeLLM, "aexecute_complex_task", structured)

    # Act
    response = await client.post(
        "/api/characters/generate/sheet",
        json={"prompt": "a thief", "parts": ["profile", "items", "combat"]},
        headers=_headers("gen_author"),
    )

    # Assert
    assert response.status_code == 200, response.text
    sheet = response.json()
    assert structured.await_count == 2
    assert sheet["name"] == "Quill"
    assert sheet["special_actions"][0]["id"] == "BACKSTAB"
    assert sheet["talents"][0]["id"] == "PICK_LOCKS"
    assert "starting_inventory" not in sheet and "starting_equipment" not in sheet
    assert "ADVENTURE SETTING" not in structured.call_args_list[1].args[1]


# --- single fields ----------------------------------------------------------------------------


def test_field_prompt_shows_the_character_and_the_current_text():
    # Arrange
    sheet = {"name": "Tamsin", "role": "Adventurer", "goal": "Leave town", "tags": ["rogue"]}

    # Act
    empty = build_field_prompt("description", sheet, "a weaver's daughter", "Title: Alderford")
    filled = build_field_prompt("goal", sheet)

    # Assert
    assert "Tamsin" in empty
    assert "Goal: Leave town" in empty
    assert "a weaver's daughter" in empty
    assert "Alderford" in empty
    assert "better version" not in empty
    assert "Goal: Leave town" not in filled
    assert filled.endswith("Leave town")


def test_field_values_are_cleaned():
    # Act / Assert
    assert field_value("tags", "Thief, night owl\nelf") == ["thief", "night-owl", "elf"]
    assert field_value("name", '"Quill"\n') == "Quill"
    assert len(field_value("teaser", "word " * 60)) <= 160


@pytest.mark.asyncio
async def test_field_endpoints(client, monkeypatch):
    # Arrange
    template_id = await _seed()
    simple = AsyncMock(return_value="Grew up between looms.")
    monkeypatch.setattr(_FakeLLM, "aexecute_simple_task", simple)
    editor_url = f"/api/adventures/{template_id}/editor/heroes/generate-field"
    body = {"field": "description", "sheet": {"name": "Tamsin"}}

    # Act
    editor = await client.post(editor_url, json=body, headers=_headers("gen_author"))
    editor_prompt = simple.call_args.kwargs
    foreign = await client.post(editor_url, json=body, headers=_headers("gen_stranger"))
    library_url = "/api/characters/generate/field"
    library = await client.post(library_url, json=body, headers=_headers("gen_stranger"))
    library_prompt = simple.call_args.kwargs
    unknown = await client.post(library_url, json={"field": "hp"}, headers=_headers("gen_stranger"))
    simple.return_value = " "
    blank = await client.post(library_url, json=body, headers=_headers("gen_stranger"))

    # Assert
    assert editor.json() == library.json() == {"description": "Grew up between looms."}
    assert "Drowned City" in editor_prompt["user_prompt"]
    assert "German" in editor_prompt["system_prompt"]
    assert "Drowned City" not in library_prompt["user_prompt"]
    assert (foreign.status_code, unknown.status_code, blank.status_code) == (404, 422, 502)
