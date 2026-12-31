"""The speaker's line of a choice dialog in the story feed."""

import pytest
from sqlalchemy import select

from backend.api.routes.adventures.dialog_service import DialogChoiceResolver
from backend.engine.scripting.dialog import client_dialog, pending_dialog
from backend.engine.scripting.dialog_line import choice_text, dialog_line
from backend.models.chat import ChatMessage
from tests.conftest import TestSessionLocal
from tests.test_script_dialog import _manager

ASK = "tw.dialog.choose('Which wire?', ['Red', 'Blue'], on_choice='on_bomb_wire', speaker='Evelyn')"


@pytest.mark.parametrize(
    ("speaker", "prompt", "expected"),
    [
        ("Evelyn", "Who sent you?", 'Evelyn: "Who sent you?"'),
        ("Evelyn", '"Who sent you?"', 'Evelyn: "Who sent you?"'),
        ("Evelyn", 'He wrote "stop" on it.', "Evelyn: \"He wrote 'stop' on it.\""),
        ("Brom", 'Brom nods. "Long road?"', 'Brom nods.\n\nBrom: "Long road?"'),
        ("Unit #7", "Halt.", '**Unit #7:** "Halt."'),
        ("Brom", "One.\n\nTwo.", 'Brom: "One."\n\nBrom: "Two."'),
        ("Ada", 'Look:\n```\nprint("x")\n```', 'Ada: "Look:"\n\n```\nprint("x")\n```'),
        (None, "The panel hums.", None),
        ("Evelyn", "", None),
    ],
)
def test_dialog_line(speaker, prompt, expected):
    assert dialog_line({"speaker": speaker, "prompt": prompt}) == expected


@pytest.mark.parametrize(
    ("speaker", "label", "expected"),
    [
        ("Evelyn", "Nobody.", '"Nobody."'),
        ("Evelyn", '"Nobody."', '"Nobody."'),
        ("Evelyn", 'What is "The Well"?', "\"What is 'The Well'?\""),
        ("Evelyn", "I'll take it. [250 Gold]", '"I\'ll take it." [250 Gold]'),
        ("Evelyn", "[Leave]", "[Leave]"),
        ("Evelyn", 'You nod. "Fine."', 'You nod. "Fine."'),
        ("Evelyn", "Run `ls`", "Run `ls`"),
        (None, "Red", "Red"),
    ],
)
def test_choice_text(speaker, label, expected):
    assert choice_text({"speaker": speaker, "prompt": "Well?"}, label) == expected


async def _open(db, script: str):
    manager = await _manager(db)
    manager.state.entity_states = {}
    await manager._execute_inline_script(script, "on_interact", "BOMB")
    await db.commit()
    return manager, pending_dialog(manager.state.entity_states)


async def _chat(db) -> list[str]:
    rows = await db.execute(select(ChatMessage.content).order_by(ChatMessage.created_at))
    return list(rows.scalars().all())


@pytest.mark.asyncio
async def test_answer_saves_the_shown_line_before_the_choice():
    async with TestSessionLocal() as db:
        # Arrange
        manager, dialog = await _open(db, ASK)
        shown = client_dialog(dialog)["line"]

        # Act
        result = await DialogChoiceResolver(manager).resolve(dialog["id"], 0, None)

        # Assert
        chat = await _chat(db)
        assert shown == 'Evelyn: "Which wire?"'
        assert chat.index(shown) < chat.index('[Choice] "Red"')
        assert result["messages"][0] == shown


@pytest.mark.asyncio
async def test_dialog_without_speaker_saves_only_the_choice():
    async with TestSessionLocal() as db:
        # Arrange
        manager, dialog = await _open(db, ASK.replace(", speaker='Evelyn'", ""))

        # Act
        await DialogChoiceResolver(manager).resolve(dialog["id"], 0, None)

        # Assert
        assert not any("Which wire?" in content for content in await _chat(db))
