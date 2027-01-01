from types import SimpleNamespace

import pytest
from sqlalchemy import select

from backend.core.auth import create_access_token, get_password_hash
from backend.engine.rules.hints import HINTS_KEY, MAX_HINTS_PER_CHAPTER, add_hint, chapter_hints
from backend.engine.rules.sequence_walkthrough import (
    apply_legacy_walkthrough,
    format_walkthrough_steps,
    sequence_walkthrough_steps,
)
from backend.engine.rules.walkthrough_unlocks import revealed_sequence_ids, walkthrough_status
from backend.engine.turn.buzz_hint import spoken_hint
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.chat import ChatMessage
from backend.models.game_session import GameSession
from backend.models.session_state import SessionState
from backend.models.user import User
from tests.conftest import TestSessionLocal

_SEQUENCES = [
    {"id": "SEQ_2", "order": 2, "title": "The Vault", "walkthrough": "Open the vault."},
    {
        "id": "SEQ_1",
        "order": 1,
        "title": "The Temple",
        "walkthrough": "1. Enter temple\n2. Solve puzzle",
    },
    {"id": "SEQ_3", "order": 3, "title": "Epilogue", "walkthrough": ""},
]


def test_sequence_walkthrough_steps_follow_story_order_and_mark_active():
    # Act
    steps = sequence_walkthrough_steps(_SEQUENCES, active_sequence_id="SEQ_2")

    # Assert
    assert [step["title"] for step in steps] == ["The Temple", "The Vault (current)"]
    assert steps[0]["content"] == "1. Enter temple\n2. Solve puzzle"


def test_sequence_walkthrough_steps_default_to_first_sequence_and_format():
    # Act
    steps = sequence_walkthrough_steps(_SEQUENCES)
    text = format_walkthrough_steps(steps)

    # Assert
    assert steps[0]["title"] == "The Temple (current)"
    assert text.startswith("## The Temple (current)\n1. Enter temple")
    assert sequence_walkthrough_steps(None) == []


def test_apply_legacy_walkthrough_only_converts_templates_without_sequences():
    # Arrange
    legacy = AdventureTemplate(id="legacy", title="Legacy", plot="Old plot", sequences=None)
    modern = AdventureTemplate(id="modern", title="Modern", sequences=list(_SEQUENCES))

    # Act
    apply_legacy_walkthrough(legacy, "Do everything.")
    apply_legacy_walkthrough(modern, "Ignored.")

    # Assert
    assert legacy.sequences[0]["id"] == "SEQ_1_MAIN"
    assert legacy.sequences[0]["walkthrough"] == "Do everything."
    assert legacy.sequences[0]["description"] == "Old plot"
    assert modern.sequences == _SEQUENCES


def test_spoken_hint_drops_stage_directions_and_surrounding_quotes():
    # Arrange
    reply = '"Open the *old* locker."\n\n*Buzz strums a chord and whispers.*\n'

    # Act
    spoken = spoken_hint(reply)

    # Assert
    assert spoken == "Open the *old* locker."


def _state(active=None, revealed=None, legacy=False):
    return SimpleNamespace(
        active_sequence_id=active,
        entity_states={"__walkthrough_revealed__": revealed} if revealed else {},
        is_walkthrough_revealed=legacy,
    )


_ADVENTURE = SimpleNamespace(sequences=_SEQUENCES)


def test_walkthrough_status_names_only_the_current_chapter():
    # Act
    sealed = walkthrough_status(_ADVENTURE, _state(active="SEQ_1"))
    legacy = walkthrough_status(_ADVENTURE, _state(active="SEQ_1", legacy=True))
    unlocked = walkthrough_status(_ADVENTURE, _state(active="SEQ_2", revealed=["SEQ_2"]))
    without_guide = walkthrough_status(_ADVENTURE, _state(active="SEQ_3", revealed=["SEQ_1"]))

    # Assert
    assert sealed["current"]["sequence_id"] == "SEQ_1" and not sealed["current_revealed"]
    assert legacy["current_revealed"] and unlocked["current_revealed"]
    assert without_guide == {"current": None, "current_revealed": False}


def test_hints_are_kept_per_chapter_and_capped(monkeypatch):
    # Arrange
    monkeypatch.setattr("backend.engine.rules.hints.flag_modified", lambda *_args: None)
    state = _state()

    # Act
    add_hint(state, "SEQ_2", "detailed", "other chapter")
    for number in range(MAX_HINTS_PER_CHAPTER + 2):
        add_hint(state, "SEQ_1", "brief", f"hint {number}")

    # Assert
    hints = chapter_hints(state, "SEQ_1")
    assert len(hints) == MAX_HINTS_PER_CHAPTER
    assert hints[-1] == {"level": "brief", "text": f"hint {MAX_HINTS_PER_CHAPTER + 1}"}
    assert [h["text"] for h in state.entity_states[HINTS_KEY]["SEQ_2"]] == ["other chapter"]


class _FakeLLM:
    """Records the prompts; answers with ``reply`` or raises it."""

    reply: str | Exception = "Look behind the altar!"
    calls: list[tuple[str, str]] = []

    def __init__(self, *_args, **_kwargs):
        pass

    async def aexecute_simple_task(self, system_prompt, user_prompt, *_args, **_kwargs):
        type(self).calls.append((system_prompt, user_prompt))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.fixture
def fake_llm(monkeypatch):
    monkeypatch.setattr("backend.engine.turn.buzz_hint.GameMasterLLM", _FakeLLM)
    monkeypatch.setattr(_FakeLLM, "reply", "Look behind the altar!")
    monkeypatch.setattr(_FakeLLM, "calls", [])
    return _FakeLLM


async def _start_session(active: str = "SEQ_1", status: str = "active") -> dict[str, str]:
    """A session of ``buzz-player`` with 200 XP; returns the auth headers."""
    async with TestSessionLocal() as db:
        user = User(username="buzz-player", hashed_password=get_password_hash("pw"), role="user")
        adventure = AdventureTemplate(
            id="adv-buzz",
            title="Buzz Adventure",
            owner_id="owner",
            sequences=[dict(seq) for seq in _SEQUENCES],
        )
        db.add_all([user, adventure])
        await db.flush()
        avatar = Avatar(
            id="av-buzz", template_id=adventure.id, user_id=user.id, name="Hero", exp=200
        )
        session = GameSession(
            id="game-buzz",
            user_id=user.id,
            avatar_id=avatar.id,
            template_id=adventure.id,
            adventure_title=adventure.title,
            status=status,
        )
        state = SessionState(
            session_id=session.id,
            template_id=adventure.id,
            avatar_id=avatar.id,
            user_id=user.id,
            current_scene_id="SCENE_1",
            active_sequence_id=active,
        )
        db.add_all([avatar, session, state])
        db.add(ChatMessage(session_id=session.id, role="assistant", content="Du stehst im Tempel."))
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(data={'sub': 'buzz-player'})}"}


async def _stored() -> tuple[int, list[str], list[str]]:
    """XP, unlocked chapters and award keys as saved in the database."""
    async with TestSessionLocal() as db:
        avatar = await db.get(Avatar, "av-buzz")
        state = (await db.execute(select(SessionState))).scalars().one()
        user = (
            (await db.execute(select(User).where(User.username == "buzz-player"))).scalars().one()
        )
        awards = [award["key"] for award in user.earned_awards or []]
        return avatar.exp, revealed_sequence_ids(state), awards


@pytest.mark.asyncio
async def test_brief_hint_costs_100_xp_and_can_be_heard_again(client, setup_test_db, fake_llm):
    # Arrange
    headers = await _start_session()
    url = "/api/adventures/game-buzz/hint"

    # Act
    before = (await client.get(url, headers=headers)).json()
    bought = (await client.post(url, headers=headers, json={"level": "brief"})).json()
    after = (await client.get(url, headers=headers)).json()

    # Assert
    assert before == {
        "available": True,
        "costs": {"brief": 100, "detailed": 250},
        "current_xp": 200,
        "last_hint": None,
    }
    assert bought["hint"] == "Look behind the altar!"
    assert (bought["cost"], bought["current_xp"]) == (100, 100)
    assert after["last_hint"] == {"level": "brief", "text": "Look behind the altar!"}
    assert await _stored() == (100, [], [])
    system_prompt, user_prompt = fake_llm.calls[0]
    assert "BRIEF HINT" in system_prompt
    assert "Solve puzzle" in user_prompt and "Du stehst im Tempel." in user_prompt
    assert "Open the vault" not in user_prompt  # a later chapter


@pytest.mark.asyncio
async def test_detailed_hint_costs_250_xp_unlocks_the_agent_guide_and_grants_the_award(
    client, setup_test_db, fake_llm
):
    # Arrange
    headers = await _start_session()
    url = "/api/adventures/game-buzz/hint"

    # Act
    await client.post(url, headers=headers, json={"level": "detailed"})
    second = await client.post(
        url, headers=headers, json={"level": "detailed", "language": "French"}
    )

    # Assert
    assert second.json()["current_xp"] == -300
    assert await _stored() == (-300, ["SEQ_1"], ["SPOILER_SEEKER"])
    system_prompt, user_prompt = fake_llm.calls[1]
    assert "Answer in French" in system_prompt
    assert "Look behind the altar!" in user_prompt.split("EARLIER HINTS")[1]


@pytest.mark.asyncio
@pytest.mark.parametrize("reply", ["  ", RuntimeError("provider down")])
async def test_failed_hint_is_not_charged(client, setup_test_db, fake_llm, reply):
    # Arrange
    headers = await _start_session()
    fake_llm.reply = reply

    # Act
    res = await client.post(
        "/api/adventures/game-buzz/hint", headers=headers, json={"level": "detailed"}
    )

    # Assert
    assert res.status_code == 502
    assert await _stored() == (200, [], [])


@pytest.mark.asyncio
@pytest.mark.parametrize("active,status", [("SEQ_3", "active"), ("SEQ_1", "completed")])
async def test_no_hint_without_walkthrough_or_after_the_end(
    client, setup_test_db, fake_llm, active, status
):
    # Arrange: SEQ_3 has no walkthrough text
    headers = await _start_session(active=active, status=status)

    # Act
    res = await client.post(
        "/api/adventures/game-buzz/hint", headers=headers, json={"level": "brief"}
    )

    # Assert
    assert res.status_code == 409
    assert fake_llm.calls == []
    assert (await _stored())[0] == 200
