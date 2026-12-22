"""A deck package carries its owner's pictures of core cards."""

from __future__ import annotations

import io
import json
import os
import zipfile
from typing import Any

import pytest
import uuid6
from httpx import AsyncClient
from sqlalchemy import select

from backend.core.config import settings
from backend.engine.cards.art import deck_art_dir
from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.packages.reader import read_package
from backend.models.user_card import UserCard
from tests.conftest import TestSessionLocal
from tests.test_cards_art import _auth_headers, _configure_server
from tests.test_cards_packages import _confirm, _deck, _export, _png, _preview, _rewrite

CORE = "CINDER_SPRITE"
PLAIN = "BRAMBLE_WARD"
AUTHOR_ART, OWN_ART, NEW_ART = _png((1, 1, 1)), _png((2, 2, 2)), _png((3, 3, 3))


@pytest.fixture(autouse=True)
def _isolate_data(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))


async def _paint(client: AsyncClient, user_id: str, headers: dict[str, str], data: bytes) -> None:
    """Seed a legacy personal core-card picture directly (direct /artwork on core is disabled)."""
    _ = client, headers
    target_dir = deck_art_dir(user_id)
    os.makedirs(target_dir, exist_ok=True)
    name = f"{uuid6.uuid7()}.png"
    with open(os.path.join(target_dir, name), "wb") as handle:
        handle.write(data)
    url = f"/data/decks/{user_id}/{name}"
    async with TestSessionLocal() as db:
        row = (
            await db.execute(
                select(UserCard).where(UserCard.user_id == user_id, UserCard.card_id == CORE)
            )
        ).scalar_one_or_none()
        if row is None:
            row = UserCard(
                id=str(uuid6.uuid7()),
                user_id=user_id,
                card_id=CORE,
                set_label=BASE_SET_CARDS[CORE].set_id,
                definition={},
                origin="base",
            )
            db.add(row)
        row.image_url = url
        await db.commit()


async def _picture(client: AsyncClient, user_id: str, headers: dict[str, str]) -> bytes | None:
    card = (await client.get(f"/api/cards/{CORE}", headers=headers)).json()
    url = card["definition"]["image_url"]
    if not url:
        return None
    with open(os.path.join(deck_art_dir(user_id), os.path.basename(url)), "rb") as handle:
        return handle.read()


async def _author_deck(client: AsyncClient) -> tuple[str, dict[str, str], str]:
    """The author's id and headers, and a deck of core cards; one of them has a picture."""
    await _configure_server()
    user_id, headers = await _auth_headers("core-author")
    await _paint(client, user_id, headers, AUTHOR_ART)
    return user_id, headers, await _deck(client, headers, [CORE, PLAIN])


def _files(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


async def _install(client: AsyncClient, headers: dict[str, str], data: bytes) -> dict[str, Any]:
    return await _confirm(client, headers, await _preview(client, headers, data, "x.deckz"))


async def test_pictures_of_core_cards_travel_with_the_deck(client: AsyncClient):
    # Arrange
    _, author, deck_id = await _author_deck(client)
    friend_id, friend = await _auth_headers("core-friend")

    # Act
    data = await _export(client, author, f"/api/decks/{deck_id}/export")
    plan = await _preview(client, friend, data, "x.deckz")
    result = await _confirm(client, friend, plan)

    # Assert: the card itself stays a reference
    files = _files(data)
    manifest = json.loads(files["talewyrd.json"])
    assert manifest["cards"] == [] and files["assets/cinder_sprite.png"] == AUTHOR_ART
    assert [entry.get("image") for entry in manifest["deck"]["cards"]] == [
        "assets/cinder_sprite.png",
        None,
    ]
    shown = [(c["card_id"], bool(c["thumbnail"]), c["takes_picture"]) for c in plan["core_cards"]]
    assert shown == [(CORE, True, True), (PLAIN, False, False)]
    assert result["pictures"] == 1
    assert await _picture(client, friend_id, friend) == AUTHOR_ART
    # Nothing is left to do, and the installed deck is passed on unchanged.
    again = await _preview(client, friend, data, "x.deckz")
    assert again["deck"]["status"] == "same"
    assert not any(card["takes_picture"] for card in again["core_cards"])
    (deck,) = (await client.get("/api/decks", headers=friend)).json()["decks"]
    assert deck["locked"]
    passed_on = await _export(client, friend, f"/api/decks/{deck['id']}/export")
    assert _files(passed_on) == files


async def test_an_import_keeps_the_players_own_picture(client: AsyncClient):
    # Arrange
    _, author, deck_id = await _author_deck(client)
    data = await _export(client, author, f"/api/decks/{deck_id}/export")
    friend_id, friend = await _auth_headers("core-own")
    await _paint(client, friend_id, friend, OWN_ART)

    # Act
    result = await _install(client, friend, data)

    # Assert: it is kept, and it does not leave with the author's deck
    assert result["pictures"] == 0
    assert await _picture(client, friend_id, friend) == OWN_ART
    passed_on = await _export(client, friend, f"/api/decks/{result['deck_id']}/export")
    assert list(_files(passed_on)) == ["talewyrd.json"]


async def test_an_installed_picture_stays_out_of_own_decks(client: AsyncClient):
    # Arrange
    _, author, deck_id = await _author_deck(client)
    friend_id, friend = await _auth_headers("core-mix")
    await _install(client, friend, await _export(client, author, f"/api/decks/{deck_id}/export"))
    own_deck = await _deck(client, friend, [CORE], name="Mine")

    # Act & Assert: only once the player painted the card themselves it goes along
    before = await _export(client, friend, f"/api/decks/{own_deck}/export")
    assert list(_files(before)) == ["talewyrd.json"]
    await _paint(client, friend_id, friend, OWN_ART)
    after = await _export(client, friend, f"/api/decks/{own_deck}/export", raise_versions=True)
    assert OWN_ART in _files(after).values()


async def test_a_new_picture_is_a_new_release_and_updates_the_old_one(client: AsyncClient):
    # Arrange
    author_id, author, deck_id = await _author_deck(client)
    path = f"/api/decks/{deck_id}/export"
    first = await _export(client, author, path)
    friend_id, friend = await _auth_headers("core-update")
    await _install(client, friend, first)
    await _paint(client, author_id, author, NEW_ART)

    # Act
    refused = await client.post(path, json={}, headers=author)
    second = await _export(client, author, path, raise_versions=True)
    result = await _install(client, friend, second)

    # Assert
    assert refused.status_code == 409
    assert result["pictures"] == 1 and await _picture(client, friend_id, friend) == NEW_ART
    assert len([n for n in os.listdir(deck_art_dir(friend_id)) if n.endswith(".png")]) == 1
    # The older file does not bring the old picture back.
    assert (await _install(client, friend, first))["pictures"] == 0
    assert await _picture(client, friend_id, friend) == NEW_ART


async def test_damaged_core_pictures_are_refused(client: AsyncClient):
    _, author, deck_id = await _author_deck(client)
    data = await _export(client, author, f"/api/decks/{deck_id}/export")
    broken = _rewrite(data, lambda manifest: None, **{"assets/cinder_sprite.png": b"no image"})

    with pytest.raises(ValueError, match="not a readable"):
        read_package(broken, "x.deckz")
