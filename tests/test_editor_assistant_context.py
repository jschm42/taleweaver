"""What the editor assistant gets to see: overview, page, references and short history."""

from types import SimpleNamespace

import pytest

from backend.api.routes.adventures.editing import assistant_history
from backend.api.routes.adventures.editing.ai_fix_context import _summarize_world_for_fix
from backend.api.routes.adventures.editing.assistant_context import build_context, mentioned_rows
from backend.api.routes.adventures.editing.assistant_findings import page_findings
from backend.api.routes.adventures.editing.assistant_references import find_references
from backend.api.routes.adventures.editing.assistant_world import find_row, world_rows
from backend.schemas.assistant import AssistantMessage, AssistantPage
from backend.schemas.validation import ValidationFinding

_LONG_TEXT = "The shore is cold. " * 60


@pytest.fixture
def payload():
    return SimpleNamespace(
        adventure={
            "title": "Harbour Lights",
            "language": "en",
            "plot": "SECRET PLOT LINE",
            "selected_tone": {"name": "Noir"},
            "world_sections": [{"id": "MAIN", "label": "Harbour"}],
            "quests": [
                {
                    "id": "Q_LAMP",
                    "title": "Light the lamp",
                    "guard_expression": "tw.player.has_item('BRASS_KEY')",
                }
            ],
            "sequences": [],
            "scripts": [
                {
                    "id": "S1",
                    "trigger": "on_enter_scene",
                    "code": "tw.player.has_item('OLD_BRASS_KEY')",
                }
            ],
        },
        scenes=[
            {"id": "PIER", "label": "Pier", "description": _LONG_TEXT, "section_id": "MAIN"},
            {"id": "TOWER", "label": "Tower", "description": "High up."},
        ],
        exits=[
            {
                "id": "GATE",
                "from_scene_id": "PIER",
                "to_scene_id": "TOWER",
                "item_to_unlock": "BRASS_KEY",
                "template_id": "t",
            }
        ],
        npcs=[{"id": "KEEPER", "name": "Mira Voss", "current_scene_id": "TOWER"}],
        objects=[
            {
                "id": "BRASS_KEY",
                "name": "Brass Key",
                "current_scene_id": "PIER",
                "image_url": "/data/key.png",
                "metadata_json": {"checks": [{"id": "C1"}]},
            }
        ],
    )


def _context(payload, *, page=None, message="Hello", level="page"):
    return build_context(
        payload, _summarize_world_for_fix(payload), page=page, message=message, level=level
    )


def test_references_name_every_place_and_only_the_exact_id(payload):
    # Arrange
    rows = world_rows(payload)

    # Act
    lines = find_references(rows, find_row(rows, "object", "brass_key"))

    # Assert
    assert [line.split(" ")[1] for line in lines] == ["exit:GATE", "quest:Q_LAMP"]


def test_page_level_shows_the_open_scene_in_full_but_not_the_plot(payload):
    # Arrange
    page = AssistantPage(
        page="scene",
        target_type="scene",
        target_id="PIER",
        values={"label": "Old Pier", "description": _LONG_TEXT},
    )

    # Act
    context = _context(payload, page=page)

    # Assert
    assert _LONG_TEXT in context
    assert 'UNSAVED INPUT (newer than the stored values): {"label": "Old Pier"}' in context
    assert "Tone: Noir" in context
    assert "- TOWER: Tower" in context
    assert "SECRET PLOT LINE" not in context


def test_adventure_level_holds_the_plot_and_all_rows(payload):
    # Act
    context = _context(payload, level="adventure")

    # Assert
    assert "SECRET PLOT LINE" in context
    assert _LONG_TEXT.strip() in context
    assert '"id": "KEEPER"' in context
    assert "template_id" not in context
    assert "key.png" not in context


def test_an_element_named_in_the_message_comes_along(payload):
    # Act
    context = _context(payload, message="Which quests use the brass key?")

    # Assert
    assert "=== OBJECT BRASS_KEY, in full ===" in context
    assert '"checks"' in context
    assert "quest:Q_LAMP" in context


def test_what_the_open_element_refers_to_comes_along(payload):
    # Arrange
    page = AssistantPage(page="exit", target_type="exit", target_id="GATE")

    # Act
    context = _context(payload, page=page)

    # Assert
    assert "=== OBJECT BRASS_KEY, in full ===" in context


def test_mentions_need_whole_words(payload):
    # Act
    found = mentioned_rows(world_rows(payload), "Where is the lighttower and Mira Vossmann?")

    # Assert
    assert found == []


def _finding(severity: str, message: str, location: str | None = None) -> ValidationFinding:
    return ValidationFinding(severity=severity, code="x", message=message, location=location)


def test_page_findings_belong_to_the_open_element_errors_first():
    # Arrange
    findings = [
        _finding("warn", "Has no voice.", "entity:MIRA"),
        _finding("error", "Scene 'HALL' names 'MIRA'.", "scene:HALL"),
        _finding("error", "Somebody else.", "entity:MIRANDA"),
    ]
    npc_page = AssistantPage(page="npc", target_type="npc", target_id="MIRA")

    # Act
    own = page_findings(findings, npc_page)

    # Assert
    assert [f.location for f in own] == ["scene:HALL", "entity:MIRA"]
    assert page_findings(findings, AssistantPage(page="tone")) == []
    assert len(page_findings(findings, AssistantPage(page="validation"))) == 3


def _history(count: int, size: int) -> list[AssistantMessage]:
    return [AssistantMessage(role="user", text=f"{i} " + "x" * size) for i in range(count)]


async def test_short_history_is_left_alone(monkeypatch):
    # Arrange
    monkeypatch.setattr(assistant_history, "GameMasterLLM", None)

    # Act
    result = await assistant_history.shorten_history(SimpleNamespace(), _history(10, 10), "old")

    # Assert
    assert result == ("old", 0)


async def test_long_history_is_summarized_by_the_small_model(monkeypatch):
    # Arrange
    calls: list[dict] = []

    class _FakeLLM:
        def __init__(self, **kwargs):
            calls.append(kwargs)

        async def aexecute_simple_task(self, **kwargs):
            calls.append(kwargs)
            return " The author wants fog. "

    monkeypatch.setattr(assistant_history, "GameMasterLLM", _FakeLLM)
    user = SimpleNamespace(llm_settings={"small_model_provider": "openai", "small_model": "tiny"})

    # Act
    summary, covered = await assistant_history.shorten_history(user, _history(10, 2000), "old")

    # Assert
    assert (summary, covered) == ("The author wants fog.", 4)
    assert calls[0]["model_category"] == "small"
    assert calls[1]["model"] == "tiny"
    assert "old" in calls[1]["user_prompt"]


def test_many_short_messages_are_summarized_too():
    # Act / Assert
    assert assistant_history.messages_to_summarize(_history(24, 1)) == 0
    assert assistant_history.messages_to_summarize(_history(25, 1)) == 19


async def test_a_failing_small_model_keeps_the_history(monkeypatch):
    # Arrange
    def _broken(**_kwargs):
        raise ValueError("no key")

    monkeypatch.setattr(assistant_history, "GameMasterLLM", _broken)

    # Act
    result = await assistant_history.shorten_history(
        SimpleNamespace(llm_settings={}), _history(10, 2000), ""
    )

    # Assert
    assert result == ("", 0)
