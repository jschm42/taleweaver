"""Group identical items in inventory display & multi-drop (#308)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from backend.engine.interaction.item_drop import drop_inventory_items
from backend.engine.interaction.script_item_apply import insert_cloned_entities
from backend.engine.party.companion_sheet import build_companion_sheet
from backend.engine.party.party_state import PartyState, store_party
from backend.engine.scripting.context import GameContext
from backend.engine.sessions.sheet_snapshot import _sync_inventory
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.session_state import SessionState
from backend.models.user import User
from backend.models.world_entity import WorldEntity, WorldScene
from tests.conftest import TestSessionLocal


async def _setup_session(
    db, *, sid: str, template_id: str, scene_id: str = "ROOM"
) -> tuple[User, AdventureTemplate, SessionState, Avatar]:
    user = (await db.execute(select(User).limit(1))).scalars().first()
    adv = AdventureTemplate(id=template_id, title=template_id, owner_id=user.id)
    db.add(adv)
    db.add(WorldScene(id=scene_id, template_id=template_id, label="Room", description="Plain."))
    avatar = Avatar(
        user_id=user.id,
        template_id=template_id,
        name="Aria",
        inventory=[],
        equipment={},
        status_effects=[],
    )
    db.add(avatar)
    await db.flush()
    state = SessionState(
        session_id=sid,
        user_id=user.id,
        template_id=template_id,
        avatar_id=avatar.id,
        current_scene_id=scene_id,
        entity_states={},
    )
    db.add(state)
    return user, adv, state, avatar


@pytest.mark.asyncio
async def test_clone_of_clone_preserves_root_origin_and_syncs_to_sheets(
    auth_client, setup_test_db
) -> None:
    async with TestSessionLocal() as db:
        _user, _adv, state, avatar = await _setup_session(
            db, sid="sess-grp-1", template_id="tpl-grp-1"
        )
        potion = WorldEntity(
            id="POTION",
            session_id="sess-grp-1",
            entity_type="OBJECT",
            name="Healing Potion",
            description="Red vial.",
            current_scene_id="ROOM",
            is_in_inventory=False,
            item_type="CONSUMABLE",
            metadata_json={"resource": {"label": "Sips", "max": 2, "current": 2}},
        )
        ally = WorldEntity(
            id="ALLY",
            session_id="sess-grp-1",
            entity_type="NPC",
            npc_type="HUMANOID",
            name="Bram",
            description="A loyal ally.",
            current_scene_id="ROOM",
            inventory=["POTION_1", "POTION_2"],
        )
        db.add_all([potion, ally])
        await db.commit()

        ctx = GameContext(
            avatar_data={"name": "Aria"},
            entities={
                "POTION": {
                    "id": "POTION",
                    "name": "Healing Potion",
                    "entity_type": "OBJECT",
                    "item_type": "CONSUMABLE",
                    "current_scene_id": "ROOM",
                    "is_in_inventory": False,
                    "metadata_json": {"resource": {"label": "Sips", "max": 2, "current": 2}},
                }
            },
        )
        c1 = ctx.objects.clone("POTION")
        assert c1 is not None and c1.id == "POTION_1"
        c2 = ctx.objects.clone("POTION_1")
        assert c2 is not None and c2.id == "POTION_2"

        await insert_cloned_entities(db, state, ctx.changeset)
        await db.commit()

        assert state.entity_states["POTION_1"]["cloned_from"] == "POTION"
        assert state.entity_states["POTION_2"]["cloned_from"] == "POTION"

        avatar.inventory = [
            {"id": "POTION", "name": "Healing Potion", "item_type": "CONSUMABLE"},
            {"id": "POTION_1", "name": "Healing Potion", "item_type": "CONSUMABLE"},
        ]
        synced = _sync_inventory(avatar, {}, {}, state.entity_states)
        assert "cloned_from" not in synced[0]
        assert synced[1]["cloned_from"] == "POTION"

        states_copy = dict(state.entity_states or {})
        store_party(states_copy, PartyState(active_id="ALLY", recruited=["ALLY"]))
        state.entity_states = states_copy
        comp_sheet = await build_companion_sheet(db, state, {})
        assert comp_sheet is not None
        assert [i["cloned_from"] for i in comp_sheet["inventory"]] == ["POTION", "POTION"]


@pytest.mark.asyncio
async def test_drop_matches_id_first_and_drop_items_respects_guards_and_hooks(
    auth_client, setup_test_db
) -> None:
    async with TestSessionLocal() as db:
        _user, adv, state, avatar = await _setup_session(
            db, sid="sess-grp-2", template_id="tpl-grp-2"
        )
        p1 = {
            "id": "POTION_1",
            "name": "Healing Potion",
            "item_type": "CONSUMABLE",
            "metadata_json": {"on_drop_text": "Dropped vial 1."},
        }
        p2 = {
            "id": "POTION_2",
            "name": "Healing Potion",
            "item_type": "CONSUMABLE",
            "metadata_json": {"on_drop_text": "Dropped vial 2."},
        }
        cursed = {
            "id": "CURSED_COIN",
            "name": "Cursed Coin",
            "item_type": "PICKABLE",
            "metadata_json": {
                "action_guards": {
                    "drop": {"expression": "False", "fail_message": "It clings to your palm."}
                }
            },
        }
        avatar.inventory = [p1, p2, cursed]
        await db.commit()

        mgr = SimpleNamespace(
            adventure=adv,
            avatar=avatar,
            state=state,
            db=db,
            game_id="sess-grp-2",
            _build_script_context=AsyncMock(return_value=GameContext(avatar_data={"name": "Aria"})),
        )
        handler = SimpleNamespace(
            manager=mgr,
            avatar=avatar,
            state=state,
            db=db,
            game_id="sess-grp-2",
            _spawn_scene_item=AsyncMock(),
            _save_chat_message=AsyncMock(),
        )

        # Single /drop targets exact ID (POTION_2), leaving POTION_1 in inventory
        msg_one, events_one = await drop_inventory_items(handler, "POTION_2", multi=False)
        assert msg_one == "You dropped Healing Potion."
        assert [i["id"] for i in avatar.inventory] == ["POTION_1", "CURSED_COIN"]
        assert events_one == [("system", "Dropped vial 2.")]

        # Multi-drop /drop_items drops POTION_1 and reports guard refusal for CURSED_COIN
        avatar.inventory = [p1, p2, cursed]
        msg_multi, events_multi = await drop_inventory_items(
            handler, "POTION_1, POTION_2, CURSED_COIN", multi=True
        )
        assert "You dropped 2x Healing Potion." in msg_multi
        assert "It clings to your palm." in msg_multi
        assert [i["id"] for i in avatar.inventory] == ["CURSED_COIN"]
        assert len(events_multi) == 2
