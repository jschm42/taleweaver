"""Installed cards and decks stay originals; copies and new releases are told apart from them."""

from __future__ import annotations

import io
import json
import os
import zipfile
from typing import Any

import pytest
from httpx import AsyncClient

from backend.core.config import settings
from backend.engine.cards.art import card_art_draft_dir, deck_art_dir
from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.packages.releases import is_raised, next_version
from backend.utils.path_security import local_path_to_data_url
from tests.test_cards_art import _auth_headers, _configure_server
from tests.test_cards_packages import (
    _card,
    _confirm,
    _deck,
    _export,
    _give_art,
    _png,
    _preview,
    edit_installed_card,
)

CARD = "HARBOR_LANTERN"
CORE = "CINDER_SPRITE"


@pytest.fixture(autouse=True)
def _isolate_data(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))


def _manifest(data: bytes) -> dict[str, Any]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return json.loads(archive.read("talewyrd.json"))


async def _get(client: AsyncClient, headers: dict[str, str], card_id: str = CARD) -> dict[str, Any]:
    return (await client.get(f"/api/cards/{card_id}", headers=headers)).json()


async def _installed(
    client: AsyncClient, *, art: bool, deck: bool = False
) -> tuple[bytes, str, dict[str, str]]:
    """A package by Jane, installed by a friend: the file and the friend's id and headers."""
    await _configure_server()
    author_id, author = await _auth_headers("prov-author")
    card_id = await _card(client, author, "Harbor Lantern", author="Jane", image_style="Ink")
    if art:
        await _give_art(author_id, card_id, _png())
    path, body = "/api/cards/export", {"card_ids": [card_id]}
    if deck:
        path, body = f"/api/decks/{await _deck(client, author, [card_id])}/export", {}
    data = await _export(client, author, path, **body)
    friend_id, friend = await _auth_headers("prov-friend")
    await _confirm(
        client, friend, await _preview(client, friend, data, "x.deckz" if deck else "x.cardz")
    )
    return data, friend_id, friend


def _draft(user_id: str) -> str:
    path = os.path.join(card_art_draft_dir(user_id), "draft.png")
    with open(path, "wb") as handle:
        handle.write(_png((9, 9, 9)))
    return local_path_to_data_url(path)


async def test_an_installed_card_is_read_only_and_its_copy_names_the_source(client: AsyncClient):
    # Arrange
    data, friend_id, friend = await _installed(client, art=True)
    original = await _get(client, friend)

    # Act
    edit = await client.put(
        f"/api/cards/{CARD}", json={**original["definition"], "might": 9}, headers=friend
    )
    art = await client.put(
        f"/api/cards/{CARD}/artwork", json={"art_draft_url": _draft(friend_id)}, headers=friend
    )
    copy = (await client.post(f"/api/cards/{CARD}/duplicate", headers=friend)).json()

    # Assert
    assert (original["state"], original["locked"], original["art_editable"]) == (
        "original",
        True,
        False,
    )
    assert (edit.status_code, art.status_code) == (403, 403)
    source = _manifest(data)["cards"][0]
    assert (copy["state"], copy["locked"]) == ("own", False)
    assert copy["definition"]["based_on"] == {
        "name": "Harbor Lantern",
        "author": "Jane",
        "version": "1.0",
        "origin_id": source["origin_id"],
    }
    # The copy has a picture of its own, and an edit cannot drop the source.
    assert copy["definition"]["image_url"] != original["definition"]["image_url"]
    assert len(os.listdir(deck_art_dir(friend_id))) >= 2
    url = f"/api/cards/{copy['id']}"
    changed = {**copy["definition"], "might": 9, "based_on": None}
    saved = (await client.put(url, json=changed, headers=friend)).json()["definition"]
    assert (saved["might"], saved["based_on"]) == (9, copy["definition"]["based_on"])
    # Shared on, it is another work that still names its source.
    packed = _manifest(await _export(client, friend, "/api/cards/export", card_ids=[copy["id"]]))
    assert packed["cards"][0]["origin_id"] != source["origin_id"]
    assert packed["cards"][0]["definition"]["based_on"]["author"] == "Jane"


async def test_a_personal_picture_never_changes_or_leaves_with_the_original(client: AsyncClient):
    # Arrange: the author gave the card no artwork
    data, friend_id, friend = await _installed(client, art=False)

    # Act
    payload = {"image_prompt": "a lamp", "image_style": "Oil", "art_draft_url": _draft(friend_id)}
    shown = await client.put(f"/api/cards/{CARD}/artwork", json=payload, headers=friend)

    # Assert: the player sees the picture, the card is still the original
    assert shown.status_code == 200, shown.text
    card = await _get(client, friend)
    assert card == shown.json() and card["state"] == "original" and card["art_editable"]
    assert card["definition"]["image_url"] and card["definition"]["image_prompt"] == "a lamp"
    assert (await _preview(client, friend, data, "x.cardz"))["cards"][0]["status"] == "same"
    again = _manifest(await _export(client, friend, "/api/cards/export", card_ids=[CARD]))
    assert again["cards"] == _manifest(data)["cards"]


@pytest.mark.parametrize("picked", [False, True])
async def test_a_personal_picture_is_no_deck_cover_in_an_export(client: AsyncClient, picked: bool):
    # Arrange: an own deck of an original and a core card, both with personal pictures
    _, friend_id, friend = await _installed(client, art=False)
    for card_id in (CARD, CORE):
        payload = {"art_draft_url": _draft(friend_id)}
        res = await client.put(f"/api/cards/{card_id}/artwork", json=payload, headers=friend)
        assert res.status_code == 200, res.text
    cover = {"source": "card", "card_id": CARD} if picked else {"source": "auto"}
    deck_id = await _deck(client, friend, [CARD, CORE], cover=cover)

    # Act
    data = await _export(client, friend, f"/api/decks/{deck_id}/export")

    # Assert: the player sees a cover; the file only has the picture of the core card
    deck = (await client.get(f"/api/decks/{deck_id}", headers=friend)).json()
    assert deck["cover"]["image_url"]
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert archive.namelist() == ["talewyrd.json", "assets/cinder_sprite.png"]
    manifest = _manifest(data)
    assert "cover" not in manifest["package"] and "image" not in manifest["cards"][0]


async def test_a_personal_picture_keeps_an_installed_deck_original(client: AsyncClient):
    # Arrange: the author picked a card without artwork as the cover
    await _configure_server()
    _, author = await _auth_headers("prov-cover-a")
    card_id = await _card(client, author, "Harbor Lantern", author="Jane")
    cover = {"source": "card", "card_id": card_id}
    deck_id = await _deck(client, author, [card_id], cover=cover)
    data = await _export(client, author, f"/api/decks/{deck_id}/export")
    friend_id, friend = await _auth_headers("prov-cover-b")
    await _confirm(client, friend, await _preview(client, friend, data, "x.deckz"))

    # Act
    payload = {"art_draft_url": _draft(friend_id)}
    res = await client.put(f"/api/cards/{CARD}/artwork", json=payload, headers=friend)

    # Assert
    assert res.status_code == 200, res.text
    (deck,) = (await client.get("/api/decks", headers=friend)).json()["decks"]
    assert deck["locked"] is True
    assert (await _preview(client, friend, data, "x.deckz"))["deck"]["status"] == "same"


async def test_core_cards_take_only_a_picture(client: AsyncClient):
    await _configure_server()
    user_id, headers = await _auth_headers("prov-core")
    _, other = await _auth_headers("prov-other")
    route = f"/api/cards/{CORE}/artwork"

    payload = {"image_prompt": "a spark", "art_draft_url": _draft(user_id), "flavor": "Mine."}
    card = (await client.put(route, json=payload, headers=headers)).json()

    assert (card["state"], card["locked"], card["readonly"]) == ("core", True, True)
    assert card["definition"]["image_url"] and card["definition"]["image_prompt"] == "a spark"
    assert card["definition"]["flavor"] == BASE_SET_CARDS[CORE].flavor
    other_card = await _get(client, other, CORE)
    assert other_card["definition"]["image_url"] == f"/card-art/{CORE}.webp"
    assert other_card["definition"]["image_url"] != card["definition"]["image_url"]
    copy = (await client.post(f"/api/cards/{CORE}/duplicate", headers=headers)).json()
    assert copy["definition"]["based_on"]["origin_id"] == f"CORE:{CORE}"
    own = await client.put(f"/api/cards/{copy['id']}/artwork", json={}, headers=headers)
    assert own.status_code == 409


async def test_a_card_changed_before_the_lock_is_exported_as_another_work(client: AsyncClient):
    # Arrange: edits of installed cards used to be possible
    data, friend_id, friend = await _installed(client, art=True)
    await edit_installed_card(friend_id, might=12)
    assert (await _get(client, friend))["state"] == "modified"

    # Act
    packed = _manifest(await _export(client, friend, "/api/cards/export", card_ids=[CARD]))

    # Assert
    source = _manifest(data)["cards"][0]["origin_id"]
    entry = packed["cards"][0]
    assert entry["origin_id"] != source
    assert entry["definition"]["based_on"]["origin_id"] == source
    assert entry["definition"]["author"] == "prov-friend"
    assert (await _get(client, friend))["state"] == "own"


async def test_an_installed_deck_is_changed_in_a_copy(client: AsyncClient):
    # Arrange
    data, _, friend = await _installed(client, art=True, deck=True)
    (deck,) = (await client.get("/api/decks", headers=friend)).json()["decks"]
    url = f"/api/decks/{deck['id']}"
    body = {"name": "Mine", "variant": "quick", "cards": deck["cards"]}

    # Act
    refused = await client.put(url, json=body, headers=friend)
    added = await client.post(
        f"/api/cards/{CORE}/add-to-decks", json={"deck_ids": [deck["id"]]}, headers=friend
    )
    copy = (await client.post(f"{url}/duplicate", headers=friend)).json()
    saved = await client.put(f"/api/decks/{copy['id']}", json=body, headers=friend)
    forged = {"release": "9.0.0", "author": "Somebody"}
    passed_on = _manifest(await _export(client, friend, f"{url}/export", package=forged))
    own = _manifest(await _export(client, friend, f"/api/decks/{copy['id']}/export"))

    # Assert
    source = _manifest(data)["package"]
    assert deck["locked"] is True and refused.status_code == 403
    assert added.json()["results"][0]["added"] is False
    assert copy["locked"] is False and saved.status_code == 200
    assert {key: passed_on["package"][key] for key in ("origin_id", "release", "author")} == {
        key: source[key] for key in ("origin_id", "release", "author")
    }
    assert own["package"]["origin_id"] != source["origin_id"]
    assert own["package"]["based_on"]["origin_id"] == source["origin_id"]


async def test_a_changed_card_needs_a_new_version(client: AsyncClient):
    # Arrange: version 1.0 is out
    await _configure_server()
    user_id, headers = await _auth_headers("prov-release")
    card_id = await _card(client, headers, "Harbor Lantern")
    deck_id = await _deck(client, headers, [card_id])
    path = f"/api/decks/{deck_id}/export"
    first = _manifest(await _export(client, headers, path))
    assert _manifest(await _export(client, headers, path)) == first
    assert (await _get(client, headers))["released_version"] == "1.0"

    # Act: a picture drawn later is a change like any other
    await _give_art(user_id, card_id, _png())
    refused = await client.post(path, json={}, headers=headers)
    raised = _manifest(await _export(client, headers, path, raise_versions=True))

    # Assert
    assert refused.status_code == 409
    assert refused.json()["detail"]["changed_since_release"] == [
        "Harbor Lantern (1.0)",
        "Harbor (1.0.0)",
    ]
    assert raised["cards"][0]["definition"]["version"] == "1.1"
    assert raised["cards"][0]["origin_id"] == first["cards"][0]["origin_id"]
    assert raised["package"]["release"] == "1.0.1"
    assert (await _get(client, headers))["definition"]["version"] == "1.1"


async def test_copies_that_play_like_the_original_share_its_limit(client: AsyncClient):
    await _configure_server()
    _, headers = await _auth_headers("prov-limit")
    copy = (await client.post(f"/api/cards/{CORE}/duplicate", headers=headers)).json()
    deck = {"name": "x", "cards": [{"card_id": cid, "count": 2} for cid in (CORE, copy["id"])]}

    async def alike() -> list[str]:
        res = await client.post("/api/decks/validate", json=deck, headers=headers)
        return [error for error in res.json()["errors"] if "play alike" in error]

    assert len(await alike()) == 1
    changed = {**copy["definition"], "might": 3}
    await client.put(f"/api/cards/{copy['id']}", json=changed, headers=headers)
    assert await alike() == []


def test_version_numbers_only_go_up():
    raised = {old: next_version(old) for old in ("1.0", "1.2.9", "beta", "beta.1", "v2")}
    assert raised == {
        "1.0": "1.1",
        "1.2.9": "1.2.10",
        "beta": "beta.1",
        "beta.1": "beta.2",
        "v2": "v3",
    }
    assert all(is_raised(new, old) for old, new in raised.items())
    assert not is_raised("0.9", "1.0") and not is_raised("1.0.0", "1.0")
    assert len(next_version("9" * 32)) <= 32
