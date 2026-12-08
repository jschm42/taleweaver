import pytest
from sqlalchemy import select

from backend.api.routes.adventures.sessions import start_session_for_template
from backend.models.adventure_template import AdventureTemplate
from backend.models.chat import ChatMessage
from backend.models.game_session import GameSession
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene

pytestmark = pytest.mark.asyncio


async def test_session_isolation_from_template(auth_client, setup_test_db):
    """Verifies that a session is a full snapshot and remains playable if the template is modified/deleted."""
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        user_res = await db.execute(select(User).limit(1))
        user = user_res.scalars().first()

        # 1. Create a Template
        adv = AdventureTemplate(
            id="template-1",
            owner_id=user.id,
            title="Snapshot Test",
            plot="Original Plot",
            rules="Original Rules",
            is_ready=True,
        )
        db.add(adv)

        scene = WorldScene(
            id="SCENE_A",
            template_id="template-1",
            label="Original Scene",
            description="Original Desc",
        )
        db.add(scene)

        npc = WorldEntity(
            id="NPC_A",
            template_id="template-1",
            entity_type="NPC",
            name="Original NPC",
            description="Original Desc",
            current_scene_id="SCENE_A",
        )
        db.add(npc)

        await db.commit()

        # 2. Start Session
        result = await start_session_for_template("template-1", db, user)
        session_id = result["game_id"]

        # 3. Modify Template
        adv.plot = "CHANGED PLOT"
        scene.label = "CHANGED SCENE"
        npc.name = "CHANGED NPC"
        await db.commit()

        # 4. Verify Session still has original data
        state_res = await db.execute(
            select(SessionState).where(SessionState.session_id == session_id)
        )
        state = state_res.scalars().first()
        assert state.plot == "Original Plot"

        scene_res = await db.execute(
            select(WorldScene).where(
                WorldScene.session_id == session_id, WorldScene.id == "SCENE_A"
            )
        )
        sess_scene = scene_res.scalars().first()
        assert sess_scene.label == "Original Scene"

        npc_res = await db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == session_id, WorldEntity.id == "NPC_A"
            )
        )
        sess_npc = npc_res.scalars().first()
        assert sess_npc.name == "Original NPC"

        # 5. Delete Template and check session integrity
        await db.delete(adv)
        await db.commit()

        # SessionState should still exist (it has template_id but it's just a ref, the data is in state)
        # Note: If there's a FK constraint it might fail, but let's see.
        # In our models, template_id is often just a string.

        db.expire_all()
        state_res = await db.execute(
            select(SessionState).where(SessionState.session_id == session_id)
        )
        state = state_res.scalars().first()
        assert state is not None
        assert state.plot == "Original Plot"


async def test_session_stat_cloning(auth_client, setup_test_db):
    """Verifies that NPC stats (HP, Mana, Stamina) are correctly cloned into the session."""
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        user_res = await db.execute(select(User).limit(1))
        user = user_res.scalars().first()

        adv = AdventureTemplate(id="temp-stat", owner_id=user.id, title="Stat Test", is_ready=True)
        db.add(adv)

        npc = WorldEntity(
            id="NPC_STAT",
            template_id="temp-stat",
            entity_type="NPC",
            name="Beefy NPC",
            description="Beefy NPC",
            current_scene_id="START",
            hp=500,
            max_hp=500,
            stamina=300,
            max_stamina=300,
            mana=100,
            max_mana=100,
        )
        db.add(npc)
        await db.commit()

        result = await start_session_for_template("temp-stat", db, user)
        session_id = result["game_id"]

        npc_res = await db.execute(
            select(WorldEntity).where(
                WorldEntity.session_id == session_id, WorldEntity.id == "NPC_STAT"
            )
        )
        sess_npc = npc_res.scalars().first()

        assert sess_npc.hp == 500
        assert sess_npc.stamina == 300
        assert sess_npc.mana == 100


async def test_session_copying(auth_client, setup_test_db):
    """Verifies that duplicating a session clones all entities and metadata correctly."""
    from backend.api.routes.adventures.sessions import copy_session
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        user_res = await db.execute(select(User).limit(1))
        user = user_res.scalars().first()

        # 1. Create a Template
        adv = AdventureTemplate(
            id="template-copy",
            owner_id=user.id,
            title="Copy Source Template",
            plot="Copy Plot",
            is_ready=True,
        )
        db.add(adv)
        await db.commit()

        # 2. Start Session
        result = await start_session_for_template("template-copy", db, user)
        session_id = result["game_id"]

        # 3. Add custom world scenes / entities to session
        scene = WorldScene(
            id="CUSTOM_SCENE",
            session_id=session_id,
            label="Custom Label",
            description="Custom Desc",
        )
        db.add(scene)

        entity = WorldEntity(
            id="CUSTOM_NPC",
            session_id=session_id,
            entity_type="NPC",
            name="Custom NPC",
            description="Custom NPC Desc",
            current_scene_id="CUSTOM_SCENE",
        )
        db.add(entity)

        msg = ChatMessage(session_id=session_id, role="user", content="Hello, world")
        db.add(msg)

        await db.commit()

        # 4. Copy Session
        copy_res = await copy_session(session_id, db, user)
        new_session_id = copy_res["game_id"]

        # 5. Verify cloned entities
        copied_sess_res = await db.execute(
            select(GameSession).where(GameSession.id == new_session_id)
        )
        copied_sess = copied_sess_res.scalars().first()
        assert copied_sess is not None
        assert copied_sess.copied_from_id == session_id
        assert copied_sess.adventure_title == "Kopie von Copy Source Template"

        # Verify Scenes cloned
        scenes_res = await db.execute(
            select(WorldScene).where(WorldScene.session_id == new_session_id)
        )
        copied_scenes = scenes_res.scalars().all()
        assert len(copied_scenes) > 0
        assert any(s.id == "CUSTOM_SCENE" and s.label == "Custom Label" for s in copied_scenes)

        # Verify Entities cloned
        entities_res = await db.execute(
            select(WorldEntity).where(WorldEntity.session_id == new_session_id)
        )
        copied_entities = entities_res.scalars().all()
        assert len(copied_entities) > 0
        assert any(e.id == "CUSTOM_NPC" and e.name == "Custom NPC" for e in copied_entities)

        # Verify Messages cloned
        messages_res = await db.execute(
            select(ChatMessage).where(ChatMessage.session_id == new_session_id)
        )
        copied_messages = messages_res.scalars().all()
        assert len(copied_messages) > 0
        assert any(m.role == "user" and m.content == "Hello, world" for m in copied_messages)


async def test_session_start_emits_metadata_system_message(auth_client, setup_test_db):
    """Verifies that starting a session for a template with metadata emits a system message before the intro."""
    from tests.conftest import TestSessionLocal

    async with TestSessionLocal() as db:
        user_res = await db.execute(select(User).limit(1))
        user = user_res.scalars().first()

        # 1. Create a Template with creator, copyright, and license info
        adv = AdventureTemplate(
            id="template-metadata-test",
            owner_id=user.id,
            title="Metadata Test Adventure",
            intro_text="Welcome to the metadata test.",
            creator="Alice",
            copyright="© 2026 Alice",
            license="MIT",
            is_ready=True,
        )
        db.add(adv)
        await db.commit()

        # 2. Start Session
        result = await start_session_for_template("template-metadata-test", db, user)
        session_id = result["game_id"]

        # 3. Retrieve chat messages for the session in order of creation/insertion
        messages_res = await db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.asc())
        )
        messages = messages_res.scalars().all()

        # We expect at least two system messages:
        # First one should be the metadata string, second one should be the intro text
        assert len(messages) >= 2

        # The metadata message must come before the intro text message
        meta_msg = messages[-2]
        intro_msg = messages[-1]

        import json

        assert meta_msg.role == "license_info"
        meta_data = json.loads(meta_msg.content)
        assert meta_data["creator"] == "Alice"
        assert "Alice" in meta_data["copyright"]
        assert meta_data["license"] == "MIT"

        assert intro_msg.role == "system"
        assert intro_msg.content == "Welcome to the metadata test."
