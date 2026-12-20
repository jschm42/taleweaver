"""API tests for Talewyrd single-card designer, AI generator, and single-card artwork routes."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient
from PIL import Image

from backend.core.auth import create_access_token
from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.card_content import CardContent, CardContentError, card_from_content
from backend.engine.cards.card_generator import (
    CardAbilityDraftSchema,
    CardDraftSchema,
    normalize_card_draft,
)
from backend.engine.cards.models import (
    AbilityBlock,
    CardKind,
    EffectType,
    Rarity,
    TargetType,
    Trigger,
)
from backend.engine.cards.packages.content import _HASH_EXCLUDE, _hash, card_hash
from backend.models.server_settings import SERVER_SETTINGS_ID, ServerSettings
from backend.models.user import User
from backend.utils.path_security import data_url_to_local_path, local_path_to_data_url
from tests.conftest import TestSessionLocal


async def _enable_talewyrd() -> None:
    async with TestSessionLocal() as db:
        row = await db.get(ServerSettings, SERVER_SETTINGS_ID)
        if row is None:
            row = ServerSettings(id=SERVER_SETTINGS_ID)
            db.add(row)
        row.game_settings = {"talewyrd_enabled": True}
        row.t2i_settings = {"simple_model_provider": "comfyui", "simple_model": "flux-schnell"}
        await db.commit()


async def _auth_headers(username: str) -> dict[str, str]:
    async with TestSessionLocal() as db:
        user = User(username=username, hashed_password="x", role="user")
        db.add(user)
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


@pytest.mark.asyncio
async def test_custom_card_crud_metadata_guards_and_deck_cleanup(client: AsyncClient):
    # Arrange
    await _enable_talewyrd()
    owner = await _auth_headers("tw_designer_owner")
    other = await _auth_headers("tw_designer_other")

    payload = {
        "name": "Harbor Lantern",
        "set_id": "HARBOR",
        "kind": "FIGHTER",
        "cost": 2,
        "might": 2,
        "endurance": 3,
        "keywords": ["swift", "tough:2"],
        "abilities": [
            {
                "trigger": "ON_PLAY",
                "effect": "GRANT_KEYWORD",
                "target": "ALLY_FIGHTER",
                "amount": 1,
                "keyword": "spark:1",
            }
        ],
        "flavor": "A steady flame through salt fog.",
        "rarity": "UNCOMMON",
        "author": "Captain Jane",
        "copyright": "© 2026 Captain Jane",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "version": "1.2",
        "image_prompt": "Glowing brass harbor lantern held by a cloaked lookout.",
    }

    # Act: create
    create_resp = await client.post("/api/cards", json=payload, headers=owner)
    assert create_resp.status_code == 201
    created = create_resp.json()
    card_id = created["id"]
    defn = created["definition"]
    assert defn["author"] == "Captain Jane"
    assert defn["copyright"] == "© 2026 Captain Jane"
    assert defn["license"] == "CC BY 4.0"
    assert defn["version"] == "1.2"
    bad_link = {**payload, "license_url": "javascript:alert(1)"}
    assert (await client.post("/api/cards", json=bad_link, headers=owner)).status_code == 422
    assert defn["keywords"] == ["SWIFT", "TOUGH:2"]
    assert "Swift, Tough 2." in defn["rules_text"]
    assert "grant Spark 1" in defn["rules_text"]

    # Duplicate explicit ID returns 409
    dup_id_resp = await client.post("/api/cards", json={**payload, "id": card_id}, headers=owner)
    assert dup_id_resp.status_code == 409

    # Owner isolation on update & delete
    assert (
        await client.put(f"/api/cards/{card_id}", json=payload, headers=other)
    ).status_code == 404
    assert (await client.delete(f"/api/cards/{card_id}", headers=other)).status_code == 404

    # Base set cards are protected
    base_id = (await client.get("/api/cards", headers=owner)).json()["cards"][0]["id"]
    assert (
        await client.put(f"/api/cards/{base_id}", json=payload, headers=owner)
    ).status_code == 403
    assert (await client.delete(f"/api/cards/{base_id}", headers=owner)).status_code == 403

    # Update metadata and stats
    update_resp = await client.put(
        f"/api/cards/{card_id}",
        json={**payload, "version": "2.0", "author": "Jane & Crew", "might": 3},
        headers=owner,
    )
    assert update_resp.status_code == 200
    updated_def = update_resp.json()["definition"]
    assert updated_def["version"] == "2.0"
    assert updated_def["author"] == "Jane & Crew"
    assert updated_def["might"] == 3

    # Duplicate base card creates editable own copy with the player's default credits
    await client.put(
        "/api/users/me/preferences",
        json={"content_credits": {"copyright": "(c) Jane", "license": "CC0 1.0"}},
        headers=owner,
    )
    dup_resp = await client.post(f"/api/cards/{base_id}/duplicate", headers=owner)
    assert dup_resp.status_code == 201
    assert dup_resp.json()["readonly"] is False
    assert dup_resp.json()["definition"]["origin"] == "own"
    assert dup_resp.json()["definition"]["version"] == "1.0"
    assert dup_resp.json()["definition"]["copyright"] == "(c) Jane"
    assert dup_resp.json()["definition"]["license"] == "CC0 1.0"

    # Put custom card in a deck, then delete card and verify deck cleanup
    clone_deck = await client.post("/api/decks/from-starter/STARTER_EMBER_QUICK", headers=owner)
    deck_id = clone_deck.json()["id"]
    add_resp = await client.post(
        f"/api/cards/{card_id}/add-to-decks",
        json={"deck_ids": [deck_id]},
        headers=owner,
    )
    assert add_resp.status_code == 200

    del_resp = await client.delete(f"/api/cards/{card_id}", headers=owner)
    assert del_resp.status_code == 204
    deck_after = (await client.get(f"/api/decks/{deck_id}", headers=owner)).json()
    assert all(entry["card_id"] != card_id for entry in deck_after["cards"])


@pytest.mark.asyncio
async def test_card_ai_idea_and_generate_return_normalized_draft_without_saving(
    client: AsyncClient,
):
    # Arrange
    await _enable_talewyrd()
    headers = await _auth_headers("tw_ai_designer")
    fake_draft = CardDraftSchema(
        name="Clockwork Raven",
        kind=CardKind.FIGHTER,
        cost=3,
        might=2,
        endurance=0,  # Should be clamped to 1 for fighters
        duration=4,  # Should be cleared for non-seals
        keywords=["spark:2", "INVALID_KW", "swift"],
        abilities=[
            CardAbilityDraftSchema(
                trigger=Trigger.ON_DIE_ASSIGNED,
                effect=EffectType.DAMAGE,
                target=TargetType.ENEMY_FIGHTER,
                amount=2,
                die_min=5,
            )
        ],
        flavor="Its wings tick like a pocket watch.",
        rarity=Rarity.RARE,
        image_prompt="Brass mechanical raven perched on a lantern post.",
    )
    fake_llm = MagicMock()
    fake_llm.aexecute_simple_task = AsyncMock(return_value='"A nimble brass scout."')
    fake_llm.aexecute_complex_task = AsyncMock(return_value=fake_draft)

    with patch("backend.api.routes.cards_designer_api.small_llm", return_value=(fake_llm, "m")):
        # Act: idea
        idea_resp = await client.post(
            "/api/cards/idea",
            json={"prompt": "mechanical bird", "kind": "FIGHTER"},
            headers=headers,
        )
        # Act: generate
        gen_resp = await client.post(
            "/api/cards/generate",
            json={"prompt": "mechanical bird", "kind": "FIGHTER", "min_cost": 2, "max_cost": 4},
            headers=headers,
        )

    # Assert
    assert idea_resp.status_code == 200
    assert idea_resp.json()["text"] == "A nimble brass scout."

    assert gen_resp.status_code == 200
    body = gen_resp.json()
    defn = body["definition"]
    assert defn["name"] == "Clockwork Raven"
    assert defn["endurance"] == 1
    assert defn["duration"] is None
    assert defn["keywords"] == ["SPARK:2", "SWIFT"]
    assert defn["origin"] == "generated"
    assert "Spark 2, Swift." in defn["rules_text"]
    assert body["budget"]["budget"] == 12.0

    # Must not persist to DB
    all_cards = (await client.get("/api/cards", headers=headers)).json()["cards"]
    assert all(c["definition"]["name"] != "Clockwork Raven" for c in all_cards)


async def _fake_draw(**kwargs) -> str:
    """Stand-in for the image engine: writes a real image into the requested folder."""
    path = Path(kwargs["target_dir"]) / f"{kwargs['entity_id']}.png"
    Image.new("RGB", (4, 6)).save(path)
    return local_path_to_data_url(str(path))


def _file(url: str) -> Path:
    return Path(data_url_to_local_path(url) or "missing")


@pytest.mark.asyncio
async def test_art_draft_is_kept_only_by_saving_the_card(client: AsyncClient):
    # Arrange
    await _enable_talewyrd()
    owner = await _auth_headers("tw_art_owner")
    other = await _auth_headers("tw_art_other")
    card = {"name": "Salt Wisp", "kind": "TRICK", "cost": 1}

    async def draw() -> str:
        resp = await client.post(
            "/api/cards/art/draft",
            json={"name": "Salt Wisp", "kind": "TRICK", "image_prompt": "Sea mist spirit."},
            headers=owner,
        )
        assert resp.status_code == 200
        return resp.json()["image_url"]

    with patch(
        "backend.api.routes.deck_art_api.MediaEngine.generate_entity_image",
        new=AsyncMock(side_effect=_fake_draw),
    ) as engine:
        first, second, unused = await draw(), await draw(), await draw()

    # Assert: prompt keeps the format rules, drafts belong to no card yet
    assert engine.await_args.kwargs["prompt"].startswith("Sea mist spirit. Vertical 2:3")
    names = [
        c["definition"]["name"]
        for c in (await client.get("/api/cards", headers=owner)).json()["cards"]
    ]
    assert "Salt Wisp" not in names

    # Act: save with the first draft, then replace it with the second
    created = await client.post("/api/cards", json={**card, "art_draft_url": first}, headers=owner)
    assert created.status_code == 201
    card_id = created.json()["id"]
    first_kept = created.json()["definition"]["image_url"]
    assert "/drafts/" not in first_kept
    assert _file(first_kept).is_file()
    assert not _file(first).exists()

    updated = await client.put(
        f"/api/cards/{card_id}", json={**card, "art_draft_url": second}, headers=owner
    )
    second_kept = updated.json()["definition"]["image_url"]
    assert _file(second_kept).is_file()
    assert not _file(first_kept).exists()

    # Saving without a draft keeps the artwork; a used draft is gone
    plain = await client.put(f"/api/cards/{card_id}", json=card, headers=owner)
    assert plain.json()["definition"]["image_url"] == second_kept
    gone = await client.put(
        f"/api/cards/{card_id}", json={**card, "art_draft_url": second}, headers=owner
    )
    assert gone.status_code == 404

    # Another user can neither take nor delete a draft, and kept art is no draft
    stolen = await client.post("/api/cards", json={**card, "art_draft_url": unused}, headers=other)
    assert stolen.status_code == 404
    await client.post("/api/cards/art/discard", json={"image_urls": [unused]}, headers=other)
    assert _file(unused).is_file()
    discard = await client.post(
        "/api/cards/art/discard", json={"image_urls": [unused, second_kept]}, headers=owner
    )
    assert discard.status_code == 204
    assert not _file(unused).exists()
    assert _file(second_kept).is_file()


@pytest.mark.asyncio
async def test_art_prompt_is_written_from_the_card_or_improved(client: AsyncClient):
    # Arrange
    await _enable_talewyrd()
    headers = await _auth_headers("tw_art_prompt")
    fake_llm = MagicMock()
    fake_llm.aexecute_simple_task = AsyncMock(return_value='"A wisp of salt."')
    route = "/api/cards/art/suggest-prompt"

    with (
        patch("backend.api.routes.cards_art_draft_api.small_llm", return_value=(fake_llm, "m")),
        patch(
            "backend.api.routes.cards_art_draft_api.enhance_image_prompt",
            new=AsyncMock(return_value="A glowing wisp."),
        ) as enhance,
    ):
        # Act
        written = await client.post(
            route, json={"name": "Salt Wisp", "flavor": "Gone by dawn."}, headers=headers
        )
        improved = await client.post(route, json={"image_prompt": "a wisp"}, headers=headers)
        empty = await client.post(route, json={}, headers=headers)

    # Assert
    assert written.json()["prompt"] == "A wisp of salt."
    assert "Gone by dawn." in fake_llm.aexecute_simple_task.await_args.kwargs["user_prompt"]
    assert improved.json()["prompt"] == "A glowing wisp."
    enhance.assert_awaited_once()
    assert empty.status_code == 400


def test_generated_sacrifice_abilities_keep_their_price_and_need_a_fighter():
    # Arrange
    ability = CardAbilityDraftSchema(
        trigger=Trigger.ON_SACRIFICE,
        effect=EffectType.DAMAGE,
        target=TargetType.ENEMY_VITALITY,
        amount=5,
        dice_cost=9,
    )
    fighter = CardDraftSchema(
        name="Giver", kind=CardKind.FIGHTER, cost=3, endurance=3, abilities=[ability]
    )

    # Act
    card = normalize_card_draft(fighter)
    trick = normalize_card_draft(fighter.model_copy(update={"kind": CardKind.TRICK}))

    # Assert
    assert card.abilities[0].dice_cost == 3
    assert card.rules_text == "Sacrifice 3 dice: deal 5 damage to enemy Vitality."
    assert trick.abilities == []


def test_sacrifice_abilities_that_cannot_work_are_refused():
    def content(kind: CardKind, effect: EffectType) -> CardContent:
        ability = AbilityBlock(trigger=Trigger.ON_SACRIFICE, effect=effect, target=TargetType.SELF)
        return CardContent(name="X", kind=kind, cost=1, endurance=1, abilities=[ability])

    with pytest.raises(CardContentError, match="Only fighters"):
        card_from_content(content(CardKind.SEAL, EffectType.DRAW), "X")
    with pytest.raises(CardContentError, match="cannot change a die"):
        card_from_content(content(CardKind.FIGHTER, EffectType.DIE_MOD), "X")


def test_cards_without_a_sacrifice_keep_their_stored_hash():
    """Installed cards would otherwise all count as changed by the player."""
    card = BASE_SET_CARDS["DICE_PEDDLER"]
    dump = card.model_dump(mode="json", exclude=_HASH_EXCLUDE)
    del dump["dice_price"]
    for ability in dump["abilities"]:
        del ability["dice_cost"], ability["per_discard"]
    assert card_hash(card, None) == _hash([dump, None])
