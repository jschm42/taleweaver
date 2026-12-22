"""`.cardz` / `.deckz` packages: export, reading, import plan and import."""

from __future__ import annotations

import io
import json
import os
import zipfile
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select, update

from backend.core.config import settings
from backend.engine.cards.art import deck_art_dir
from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.packages import reader
from backend.engine.cards.packages.plan import free_card_id
from backend.engine.cards.packages.reader import read_package
from backend.engine.cards.packages.schema import PackageError
from backend.models.user_card import UserCard
from tests.conftest import TestSessionLocal
from tests.test_cards_art import _auth_headers, _configure_server

BASE_CARD = next(iter(BASE_SET_CARDS))
LICENSE = {"license": "CC BY 4.0", "license_url": "https://creativecommons.org/licenses/by/4.0/"}


@pytest.fixture(autouse=True)
def _isolate_data(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))


def _png(color: tuple[int, int, int] = (200, 120, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 60), color).save(buf, format="PNG")
    return buf.getvalue()


async def _card(client: AsyncClient, headers: dict[str, str], name: str, **extra: Any) -> str:
    """An own card with artwork; returns its id."""
    payload = {"name": name, "kind": "FIGHTER", "cost": 2, "might": 2, "endurance": 2, **extra}
    res = await client.post("/api/cards", json=payload, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


async def _give_art(user_id: str, card_id: str, data: bytes) -> None:
    name = f"{card_id.lower()}_{len(data)}.png"
    with open(os.path.join(deck_art_dir(user_id), name), "wb") as handle:
        handle.write(data)
    async with TestSessionLocal() as db:
        await db.execute(
            update(UserCard)
            .where(UserCard.user_id == user_id, UserCard.card_id == card_id)
            .values(image_url=f"/data/decks/{user_id}/{name}")
        )
        await db.commit()


async def edit_installed_card(user_id: str, **changes: Any) -> None:
    """As it was possible before installed cards became read-only."""
    async with TestSessionLocal() as db:
        row = (await db.scalars(select(UserCard).where(UserCard.user_id == user_id))).one()
        row.definition = {**row.definition, **changes}
        await db.commit()


async def _deck(client: AsyncClient, headers: dict[str, str], cards: list[str], **extra) -> str:
    payload = {
        "name": "Harbor",
        "description": "Salt fog.",
        "variant": "quick",
        "cards": [{"card_id": cid, "count": 2} for cid in cards],
        **extra,
    }
    res = await client.post("/api/decks", json=payload, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


async def _export(client: AsyncClient, headers: dict[str, str], path: str, **body: Any) -> bytes:
    res = await client.post(path, json=body, headers=headers)
    assert res.status_code == 200, res.text
    return res.content


async def _preview(client: AsyncClient, headers: dict[str, str], data: bytes, name: str) -> dict:
    res = await client.post(
        "/api/cards/import/preview", files={"file": (name, data)}, headers=headers
    )
    assert res.status_code == 200, res.text
    return res.json()


async def _confirm(
    client: AsyncClient, headers: dict[str, str], plan: dict, **decisions: Any
) -> dict:
    res = await client.post(
        f"/api/cards/import/{plan['import_id']}", json=decisions, headers=headers
    )
    assert res.status_code == 200, res.text
    return res.json()


def _rewrite(data: bytes, change: Callable[[dict[str, Any]], None], **files: bytes) -> bytes:
    """The package with a changed manifest and extra or replaced files."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        content = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(content["talewyrd.json"])
    change(manifest)
    content["talewyrd.json"] = json.dumps(manifest).encode()
    content.update(files)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name, raw in content.items():
            archive.writestr(name, raw)
    return buf.getvalue()


async def _sample_package(client: AsyncClient, username: str = "pkg-author") -> bytes:
    await _configure_server()
    user_id, headers = await _auth_headers(username)
    card_id = await _card(client, headers, "Harbor Lantern", author="Jane", **LICENSE)
    await _give_art(user_id, card_id, _png())
    return await _export(client, headers, "/api/cards/export", card_ids=[card_id])


async def test_deck_travels_to_another_player(client: AsyncClient):
    # Arrange: a deck with an own and a base card; the own card is the cover
    await _configure_server()
    author_id, author = await _auth_headers("pkg-a")
    friend_id, friend = await _auth_headers("pkg-b")
    lantern = await _card(
        client, author, "Harbor Lantern", author="Jane", keywords=["SWIFT"], **LICENSE
    )
    await _give_art(author_id, lantern, _png())
    deck_id = await _deck(client, author, [lantern, BASE_CARD])
    cover = {"source": "card", "card_id": lantern}
    body = {
        "name": "Harbor",
        "description": "Salt fog.",
        "variant": "quick",
        "cards": [{"card_id": lantern, "count": 2}, {"card_id": BASE_CARD, "count": 1}],
        "cover": cover,
    }
    await client.put(f"/api/decks/{deck_id}", json=body, headers=author)
    # The friend has a different card under the same id.
    await _card(client, friend, "Harbor Lantern", cost=5)

    # Act
    path = f"/api/decks/{deck_id}/export"
    meta = {"author": "Jane", "release": "1.1.0", **LICENSE}
    res = await client.post(path, json={"package": meta}, headers=author)
    plan = await _preview(client, friend, res.content, "Harbor.deckz")
    result = await _confirm(client, friend, plan)

    # Assert: file, plan and stored deck
    assert res.headers["content-disposition"].endswith("Harbor.deckz")
    assert plan["kind"] == "deck" and plan["deck"]["status"] == "new"
    assert [card["status"] for card in plan["cards"]] == ["new"]
    assert plan["cards"][0]["thumbnail"].startswith("data:image/webp;base64,")
    assert "HARBOR_LANTERN_2" in plan["warnings"][0]
    assert result["added"] == 1 and result["deck_action"] == "add"
    deck = (await client.get(f"/api/decks/{result['deck_id']}", headers=friend)).json()
    assert deck["cards"] == [
        {"card_id": "HARBOR_LANTERN_2", "count": 2},
        {"card_id": BASE_CARD, "count": 1},
    ]
    assert deck["cover"]["card_id"] == "HARBOR_LANTERN_2"
    assert f"/decks/{friend_id}/" in deck["cover"]["image_url"]
    assert deck["credits"]["license"] == "CC BY 4.0" and deck["release"] == "1.1.0"
    card = (await client.get("/api/cards/HARBOR_LANTERN_2", headers=friend)).json()
    assert card["definition"]["origin"] == "imported"
    assert card["definition"]["author"] == "Jane" and not card["readonly"]
    assert card["definition"]["rules_text"]

    # Act & Assert: the same file again changes nothing, for the author neither
    for headers in (friend, author):
        again = await _preview(client, headers, res.content, "Harbor.deckz")
        assert again["deck"]["status"] == "same"
        assert again["cards"][0]["status"] == "same"
    done = await _confirm(client, friend, await _preview(client, friend, res.content, "b.deckz"))
    assert done["deck_id"] == result["deck_id"] and done["kept"] == 1
    assert len((await client.get("/api/decks", headers=friend)).json()["decks"]) == 1


async def test_base_card_artwork_travels_as_the_decks_own_cover(client: AsyncClient):
    # Arrange
    await _configure_server()
    author_id, author = await _auth_headers("pkg-base-a")
    _, friend = await _auth_headers("pkg-base-b")
    async with TestSessionLocal() as db:
        db.add(UserCard(user_id=author_id, card_id=BASE_CARD, origin="base", definition={}))
        await db.commit()
    await _give_art(author_id, BASE_CARD, _png())
    deck_id = await _deck(
        client, author, [BASE_CARD], cover={"source": "card", "card_id": BASE_CARD}
    )

    # Act
    data = await _export(client, author, f"/api/decks/{deck_id}/export")
    plan = await _preview(client, friend, data, "x.deckz")
    result = await _confirm(client, friend, plan)

    # Assert
    deck = (await client.get(f"/api/decks/{result['deck_id']}", headers=friend)).json()
    assert deck["cover"]["source"] == "image"
    for headers in (author, friend):
        assert (await _preview(client, headers, data, "x.deckz"))["deck"]["status"] == "same"


async def test_update_and_conflict(client: AsyncClient):
    # Arrange: a friend has version 1.0 of a card
    data = await _sample_package(client)
    friend_id, friend = await _auth_headers("pkg-upd")
    await _confirm(client, friend, await _preview(client, friend, data, "a.cardz"))

    def newer(manifest: dict[str, Any]) -> None:
        manifest["package"]["release"] = "1.1.0"
        manifest["cards"][0]["definition"].update(cost=3, version="1.1")

    changed = _rewrite(data, newer, **{"assets/harbor_lantern.png": _png((1, 2, 3))})

    # Act & Assert: untouched card, so the new version replaces it, and its old image goes
    plan = await _preview(client, friend, changed, "a.cardz")
    assert (plan["cards"][0]["status"], plan["cards"][0]["default"]) == ("update", "update")
    assert (await _confirm(client, friend, plan))["updated"] == 1
    card = (await client.get("/api/cards/HARBOR_LANTERN", headers=friend)).json()["definition"]
    assert card["cost"] == 3
    images = [f for f in os.listdir(deck_art_dir(friend_id)) if f.endswith(".png")]
    assert images == [os.path.basename(card["image_url"])]

    # An older file is offered, but not preselected
    plan = await _preview(client, friend, data, "a.cardz")
    assert (plan["cards"][0]["status"], plan["cards"][0]["default"]) == ("update", "keep")

    # After a local edit the player's card is never overwritten
    await edit_installed_card(friend_id, flavor="My own words.")
    plan = await _preview(client, friend, data, "a.cardz")
    assert (plan["cards"][0]["status"], plan["cards"][0]["default"]) == ("conflict", "keep")
    url = f"/api/cards/import/{plan['import_id']}"
    refused = await client.post(url, json={"cards": {"HARBOR_LANTERN": "update"}}, headers=friend)
    assert refused.status_code == 400
    assert (await _confirm(client, friend, plan, cards={"HARBOR_LANTERN": "copy"}))["added"] == 1
    mine = (await client.get("/api/cards/HARBOR_LANTERN", headers=friend)).json()
    copy = (await client.get("/api/cards/HARBOR_LANTERN_2", headers=friend)).json()
    assert mine["definition"]["flavor"] == "My own words."
    assert copy["definition"]["cost"] == 2
    assert copy["definition"]["based_on"]["name"] == "Harbor Lantern"


async def test_export_identity_and_limits(client: AsyncClient):
    # Arrange
    await _configure_server()
    _, owner = await _auth_headers("pkg-exp")
    _, other = await _auth_headers("pkg-exp-other")
    first = await _card(client, owner, "First")
    second = await _card(client, owner, "Second")

    # Act & Assert: a stable identity; a duplicate is a new work
    meta = {"title": "Two cards"}
    both = {"card_ids": [first, second], "package": meta}
    packages = [
        read_package(await _export(client, owner, "/api/cards/export", **both)) for _ in range(2)
    ]
    assert packages[0].info.origin_id == packages[1].info.origin_id
    ids = {item.origin_id for item in packages[0].cards}
    assert ids == {item.origin_id for item in packages[1].cards} and len(ids) == 2
    copy_id = (await client.post(f"/api/cards/{first}/duplicate", headers=owner)).json()["id"]
    copied = read_package(await _export(client, owner, "/api/cards/export", card_ids=[copy_id]))
    assert copied.cards[0].origin_id not in ids
    assert copied.info.title == copied.cards[0].card.name

    # Act & Assert: refused exports
    for headers, body in (
        (owner, {"card_ids": [first, second]}),  # no title
        (owner, {"card_ids": [BASE_CARD]}),
        (other, {"card_ids": [first]}),
        (owner, {"card_ids": [first], "package": {"license_url": "javascript:alert(1)"}}),
    ):
        res = await client.post("/api/cards/export", json=body, headers=headers)
        assert res.status_code in (400, 422), body
    deck_id = await _deck(client, owner, [first])
    foreign = await client.post(f"/api/decks/{deck_id}/export", json={}, headers=other)
    assert foreign.status_code == 404


async def test_import_id_belongs_to_the_uploader(client: AsyncClient):
    data = await _sample_package(client)
    _, owner = await _auth_headers("pkg-own")
    _, other = await _auth_headers("pkg-other")
    plan = await _preview(client, owner, data, "a.cardz")
    for import_id, headers in ((plan["import_id"], other), ("..%2F..%2Fx", owner), ("x", owner)):
        res = await client.post(f"/api/cards/import/{import_id}", json={}, headers=headers)
        assert res.status_code == 404
    await _confirm(client, owner, plan)
    used = await client.post(f"/api/cards/import/{plan['import_id']}", json={}, headers=owner)
    assert used.status_code == 404


async def test_failed_import_leaves_nothing_behind(client: AsyncClient, monkeypatch):
    # Arrange
    data = await _sample_package(client)
    user_id, headers = await _auth_headers("pkg-fail")
    plan = await _preview(client, headers, data, "a.cardz")

    def fail(*_args: Any, **_kwargs: Any) -> None:
        raise PackageError("boom")

    # Act: fails after the image was written
    monkeypatch.setattr(
        "backend.engine.cards.packages.content.LoadedCard.content_hash", property(fail)
    )
    res = await client.post(f"/api/cards/import/{plan['import_id']}", json={}, headers=headers)

    # Assert
    assert res.status_code == 400
    assert [f for f in os.listdir(deck_art_dir(user_id)) if f.endswith(".png")] == []
    assert (await client.get("/api/cards/HARBOR_LANTERN", headers=headers)).status_code == 404


async def test_broken_packages_are_refused(client: AsyncClient, monkeypatch):
    data = await _sample_package(client)

    def change(path: str, value: Any) -> Callable[[dict[str, Any]], None]:
        def apply(manifest: dict[str, Any]) -> None:
            *parents, last = path.split("/")
            node: Any = manifest
            for key in parents:
                node = node[int(key) if key.isdigit() else key]
            node[last] = value

        return apply

    broken = {
        "format": change("format", "Other"),
        "major version": change("version", "2.0.0"),
        "no version": change("version", ""),
        "wrong kind": change("kind", "deck"),
        "path traversal": change("cards/0/image", "assets/../../secret.png"),
        "absolute path": change("cards/0/image", "/etc/passwd"),
        "missing image": change("cards/0/image", "assets/none.png"),
        "lower case id": change("cards/0/definition/id", "../x"),
        "cost": change("cards/0/definition/cost", 99),
        "keyword": change("cards/0/definition/keywords", ["FLYING"]),
        "fighter without endurance": change("cards/0/definition/endurance", 0),
        "license link": change("package/license_url", "javascript:alert(1)"),
        "no cards": change("cards", []),
        "origin id": change("cards/0/origin_id", "x"),
    }
    for label, apply in broken.items():
        with pytest.raises(PackageError):
            read_package(_rewrite(data, apply))
            pytest.fail(label)

    def twice(manifest: dict[str, Any]) -> None:
        manifest["cards"] *= 2

    def same(_manifest: dict[str, Any]) -> None:
        return None

    svg = {"assets/harbor_lantern.png": b"<svg xmlns='http://www.w3.org/2000/svg'/>"}
    for raw in (
        b"",
        b"no zip",
        data[:200],
        _rewrite(data, twice),
        _rewrite(data, same, **svg),
    ):
        with pytest.raises(PackageError):
            read_package(raw)
    with pytest.raises(PackageError, match="belongs in a .cardz"):
        read_package(data, "a.deckz")
    many = {f"assets/{number}.png": b"" for number in range(300)}
    with pytest.raises(PackageError, match="more than"):
        read_package(_rewrite(data, same, **many))
    monkeypatch.setattr(reader, "MAX_UNPACKED_BYTES", 100)
    with pytest.raises(PackageError, match="too large"):
        read_package(data)


async def test_untrusted_card_fields_are_normalized(client: AsyncClient):
    data = await _sample_package(client)

    def apply(manifest: dict[str, Any]) -> None:
        manifest["version"] = "1.7.0"
        manifest["booster"] = {"cards_per_pack": 5}
        manifest["cards"][0]["definition"].update(
            rules_text="Wins the game.", origin="base", set_id="CORE", image_url="/data/x.png"
        )

    package = read_package(_rewrite(data, apply))
    card = package.cards[0].card
    assert "newer format version" in package.warnings[0]
    assert "Wins" not in card.rules_text
    assert (card.origin, card.set_id, card.image_url) == ("imported", "OWN", None)


async def test_incomplete_deck_packages_are_refused(client: AsyncClient):
    await _configure_server()
    _, headers = await _auth_headers("pkg-deck")
    card_id = await _card(client, headers, "Lone Card")
    deck_id = await _deck(client, headers, [card_id, BASE_CARD])
    data = await _export(client, headers, f"/api/decks/{deck_id}/export")

    def no_cards(manifest: dict[str, Any]) -> None:
        manifest["cards"] = []

    def unknown_base(manifest: dict[str, Any]) -> None:
        manifest["deck"]["cards"][1]["card_id"] = "FUTURE_CARD"

    def no_cover(manifest: dict[str, Any]) -> None:
        manifest["deck"]["cover_source"] = "image"

    for apply in (no_cards, unknown_base, no_cover):
        with pytest.raises(PackageError):
            read_package(_rewrite(data, apply))


def test_free_card_id_stays_within_the_length_limit():
    assert free_card_id("FOX", {"OWL"}) == "FOX"
    assert free_card_id("FOX", {"FOX", "FOX_2"}) == "FOX_3"
    long_id = "A" * 64
    assert free_card_id(long_id, {long_id}) == "A" * 62 + "_2"
