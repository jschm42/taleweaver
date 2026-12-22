"""Deck covers: automatic, a card of the deck, or an own image (generated or uploaded)."""

from __future__ import annotations

import io
import os
from unittest.mock import patch

import pytest
from httpx import AsyncClient
from PIL import Image

from backend.core.config import settings
from backend.engine.cards.art import card_art_draft_dir, deck_art_dir
from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.deck_cover import deck_cover, deck_cover_prompt
from backend.engine.cards.models import DeckEntry
from backend.utils.path_security import data_url_to_local_path, local_path_to_data_url
from tests.test_cards_art import _auth_headers, _configure_server


@pytest.fixture(autouse=True)
def _isolate_data(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))


def _image(size: tuple[int, int] = (600, 400), fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (30, 90, 160)).save(buf, format=fmt)
    return buf.getvalue()


def _deck(**extra) -> dict:
    first, second = list(BASE_SET_CARDS)[:2]
    cards = [{"card_id": first, "count": 1}, {"card_id": second, "count": 1}]
    return {"name": "Harbor", "variant": "quick", "cards": cards, **extra}


async def _upload(client: AsyncClient, headers: dict[str, str], data: bytes) -> str:
    res = await client.post(
        "/api/decks/cover/upload", files={"file": ("cover.png", data)}, headers=headers
    )
    assert res.status_code == 200, res.text
    return res.json()["image_url"]


def test_cover_falls_back_to_first_illustrated_card():
    # Arrange
    ids = list(BASE_SET_CARDS)[:3]
    catalog = {cid: BASE_SET_CARDS[cid].model_copy(deep=True) for cid in ids}
    for card in catalog.values():
        card.image_url = None
    entries = [DeckEntry(card_id=cid, count=1) for cid in ids[:2]]

    # Act & Assert
    assert deck_cover(entries, catalog)["image_url"] is None
    catalog[ids[1]].image_url = "/data/b.png"
    catalog[ids[2]].image_url = "/data/c.png"
    automatic = {"source": "auto", "card_id": None, "image_url": "/data/b.png"}
    assert deck_cover(entries, catalog) == automatic
    assert deck_cover(entries, catalog, card_id=ids[0]) == automatic  # no artwork
    assert deck_cover(entries, catalog, card_id=ids[2]) == automatic  # not in the deck
    assert deck_cover(entries, catalog, card_id=ids[1])["source"] == "card"
    assert deck_cover(entries, catalog, card_id=ids[1], image_url="/data/o.png") == {
        "source": "image",
        "card_id": None,
        "image_url": "/data/o.png",
    }


def test_cover_prompt_keeps_the_format_rules_for_long_prompts():
    prompt = deck_cover_prompt("x" * 5000)
    assert len(prompt) <= 1500
    assert "Vertical 2:3" in prompt and prompt.endswith("no card frame.")


async def test_uploaded_cover_is_cropped_and_replaced(client: AsyncClient):
    # Arrange
    await _configure_server()
    user_id, headers = await _auth_headers("cover-upload")

    # Act: a landscape upload becomes 2:3 and is only a draft until the deck is saved
    first = await _upload(client, headers, _image((600, 400)))
    with Image.open(data_url_to_local_path(first)) as img:
        assert img.width * 3 == pytest.approx(img.height * 2, abs=3)
    deck = (await client.post("/api/decks", json=_deck(), headers=headers)).json()
    url = f"/api/decks/{deck['id']}"
    chosen = {"source": "image", "draft_url": first}
    saved = (await client.put(url, json=_deck(cover=chosen), headers=headers)).json()

    # Assert: moved out of the drafts, kept when the deck is saved again
    kept = saved["cover"]["image_url"]
    assert saved["cover"]["source"] == "image"
    assert "/drafts/" not in kept and os.listdir(card_art_draft_dir(user_id)) == []
    for again in (_deck(), _deck(cover={"source": "image"})):
        assert (await client.put(url, json=again, headers=headers)).json()["cover"][
            "image_url"
        ] == kept

    # Act & Assert: a new image replaces the file, another choice and deleting remove it
    second = await _upload(client, headers, _image((400, 900), "JPEG"))
    chosen = {"source": "image", "draft_url": second}
    await client.put(url, json=_deck(cover=chosen), headers=headers)
    assert not os.path.exists(data_url_to_local_path(kept))
    res = await client.put(url, json=_deck(cover={"source": "auto"}), headers=headers)
    assert res.json()["cover"]["source"] == "auto"
    third = await _upload(client, headers, _image())
    chosen = {"source": "image", "draft_url": third}
    await client.put(url, json=_deck(cover=chosen), headers=headers)
    assert (await client.delete(url, headers=headers)).status_code == 204
    assert [f for f in os.listdir(deck_art_dir(user_id)) if f != "drafts"] == []


async def test_starter_copy_does_not_take_the_play_style_as_image_style(client: AsyncClient):
    await _configure_server()
    _, headers = await _auth_headers("cover-starter")
    starter = (await client.get("/api/decks", headers=headers)).json()["starter_decks"][0]
    copy = await client.post(f"/api/decks/from-starter/{starter['id']}", headers=headers)
    assert starter["image_style"] is None
    assert copy.json()["image_style"] is None


async def test_invalid_cover_choices_are_rejected(client: AsyncClient):
    # Arrange
    await _configure_server()
    _, owner = await _auth_headers("cover-owner")
    _, other = await _auth_headers("cover-other")
    foreign = await _upload(client, other, _image())
    deck = (await client.post("/api/decks", json=_deck(), headers=owner)).json()
    url = f"/api/decks/{deck['id']}"

    # Act & Assert
    for choice in (
        {"source": "image"},
        {"source": "image", "draft_url": foreign},
        {"source": "card", "card_id": list(BASE_SET_CARDS)[5]},
        {"source": "card"},
    ):
        res = await client.put(url, json=_deck(cover=choice), headers=owner)
        assert res.status_code == 400, choice
    assert os.path.exists(data_url_to_local_path(foreign))
    for data in (b"not an image", _image(fmt="GIF")):
        res = await client.post(
            "/api/decks/cover/upload", files={"file": ("cover.png", data)}, headers=owner
        )
        assert res.status_code == 400


async def test_generated_cover_uses_the_deck_texts(client: AsyncClient):
    # Arrange
    await _configure_server()
    user_id, headers = await _auth_headers("cover-draw")
    seen: list[dict] = []

    async def draw(**kwargs):
        seen.append(kwargs)
        path = os.path.join(kwargs["target_dir"], f"{kwargs['entity_id']}.png")
        with open(path, "wb") as handle:
            handle.write(_image((4, 6)))
        return local_path_to_data_url(path)

    # Act
    with patch(
        "backend.api.routes.deck_art_api.MediaEngine.generate_entity_image", side_effect=draw
    ):
        payload = {"name": "Harbor", "description": "Salt fog.", "card_names": ["Ember Fox"]}
        res = await client.post(
            "/api/decks/cover/draft", json={**payload, "image_style": "ink"}, headers=headers
        )

    # Assert
    assert res.status_code == 200, res.text
    assert f"decks/{user_id}/drafts/" in res.json()["image_url"]
    prompt = seen[0]["prompt"]
    assert all(text in prompt for text in ("Harbor", "Salt fog", "Ember Fox", "Vertical 2:3"))
    assert seen[0]["entity_type"] == "COVER"
    assert seen[0]["style_instruction"]
