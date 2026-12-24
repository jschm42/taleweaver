"""Card repositories: index, package download, admin sources and the build script."""

from __future__ import annotations

import io
import json
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select, update

from backend.api.routes import card_library_settings_api as settings_routes
from backend.core.config import settings
from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.card_content import CardContent, card_from_content
from backend.engine.cards.models import RulesVariant
from backend.engine.cards.packages.content import LoadedCard, LoadedPackage, PackageImage
from backend.engine.cards.packages.schema import (
    PackageDeck,
    PackageDeckEntry,
    PackageError,
    PackageInfo,
)
from backend.engine.cards.packages.writer import write_package
from backend.models.user_card import UserCard
from backend.models.user_card_deck import UserCardDeck
from backend.services.card_library import catalog, source_access
from backend.services.card_library.catalog import (
    CardLibraryService,
    download_package,
    parse_card_library,
)
from backend.services.card_library.details import load_outline, outline_view
from backend.services.library_core.remote_index import LibraryError
from scripts import build_card_library as script
from scripts.library_build_support import LibraryBuildError
from tests.conftest import TestSessionLocal
from tests.server_settings_helpers import seed_server_settings
from tests.test_cards_packages import edit_installed_card

BASE = "https://cards.example.org/repo"
ADMIN = "/api/settings/card-library"
LIBRARY = "/api/cards/library"
BASE_CARD = next(iter(BASE_SET_CARDS))
DECK_ID = "6f0c2b1e-0d0f-4a57-9c39-0f5a3c1d7e21"


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(settings, "CARD_LIBRARY_URL", BASE)
    catalog._CACHES.clear()
    yield
    catalog._CACHES.clear()


def _image() -> PackageImage:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 60), (200, 120, 40)).save(buffer, format="PNG")
    return PackageImage(buffer.getvalue(), "png")


def _package(kind: str = "deck", **info: Any) -> LoadedPackage:
    content = CardContent(
        name="Harbor Lantern", kind="FIGHTER", cost=2, might=2, endurance=2, license="CC BY 4.0"
    )
    card = card_from_content(content, "HARBOR_LANTERN", origin="imported")
    meta = {"title": "Harbor Smugglers", "license": "CC BY 4.0", "age_rating": 12} | info
    deck = PackageDeck(
        variant=RulesVariant.QUICK,
        cards=[
            PackageDeckEntry(card_id=BASE_CARD, count=1, base=True),
            PackageDeckEntry(card_id="HARBOR_LANTERN", count=2),
        ],
    )
    return LoadedPackage(
        kind="deck" if kind == "deck" else "cards",
        info=PackageInfo(**{"origin_id": DECK_ID} | meta),
        cards=[LoadedCard(str(uuid.uuid5(uuid.NAMESPACE_OID, "lantern")), card, _image())],
        deck=deck if kind == "deck" else None,
        cover=_image(),
    )


def _archive(tmp_path: Path, package: LoadedPackage, name: str) -> Path:
    path = tmp_path / name
    path.write_bytes(write_package(package))
    return path


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    """A built repository with one deck and one card pack."""
    root = tmp_path / "repo"
    pack = _package("cards", origin_id=str(uuid.uuid4()), title="Harbor Town", age_rating=18)
    archives = [
        _archive(tmp_path, _package(), "deck.deckz"),
        _archive(tmp_path, pack, "pack.cardz"),
    ]
    args = ["unpack", str(root), *map(str, archives), "--name", "Test cards"]
    assert script.main(args) == 0
    return root


def _service(root: Path) -> CardLibraryService:
    """Serves ``root`` as the built-in source."""

    def answer(request: httpx.Request) -> httpx.Response:
        path = root / str(request.url).removeprefix(BASE + "/")
        return (
            httpx.Response(200, content=path.read_bytes())
            if path.is_file()
            else (httpx.Response(404))
        )

    return CardLibraryService(httpx.AsyncClient(transport=httpx.MockTransport(answer)))


async def test_repository_round_trip(repository: Path):
    # Act
    service = _service(repository)
    library = await service.get_library()
    deck = service.resolve_entry(library, DECK_ID)
    data, package = await download_package(deck, service)

    # Assert: the index describes both packages
    assert library.name == "Test cards" and library.skipped == 0
    assert [(e.kind, e.folder) for e in library.packages] == [
        ("deck", "decks/harbor-smugglers"),
        ("cards", "cards/harbor-town"),
    ]
    assert [(c.name, c.count, c.base) for c in deck.cards] == [
        (BASE_SET_CARDS[BASE_CARD].name, 1, True),
        ("Harbor Lantern", 2, False),
    ]
    assert service.url(deck.folder, deck.cover) == f"{BASE}/decks/harbor-smugglers/assets/cover.png"
    # and the download is the importable package
    assert package.kind == "deck" and package.cards[0].card.name == "Harbor Lantern"
    assert data[:2] == b"PK"


async def test_pictures_of_core_cards_are_part_of_the_repository(tmp_path: Path):
    # Arrange
    root, package = tmp_path / "repo", _package()
    package.core_pictures = {BASE_CARD: _image()}

    # Act
    assert script.main(["unpack", str(root), str(_archive(tmp_path, package, "d.deckz"))]) == 0
    service = _service(root)
    entry = (await service.get_library()).packages[0]
    _, downloaded = await download_package(entry, service)
    outline = await load_outline(entry, service)

    # Assert: the browser shows the picture, unless the player has their own
    asset = f"assets/{BASE_CARD.lower()}.png"
    assert asset in entry.files and entry.cards[0].image == asset
    assert downloaded.core_pictures == package.core_pictures
    painted = BASE_SET_CARDS[BASE_CARD].model_copy(update={"image_url": "/data/mine.png"})
    for card, url in (
        (BASE_SET_CARDS[BASE_CARD], f"{BASE}/{entry.folder}/{asset}"),
        (painted, "/data/mine.png"),
    ):
        shown = outline_view(outline, {**BASE_SET_CARDS, BASE_CARD: card})["cards"][0]
        assert shown["definition"]["image_url"] == url


async def test_download_refuses_a_package_that_is_not_the_listed_one(repository: Path):
    # Arrange
    service = _service(repository)
    entry = (await service.get_library()).packages[0]
    path = repository / "decks/harbor-smugglers/talewyrd.json"
    path.write_text(path.read_text(encoding="utf-8").replace(DECK_ID, str(uuid.uuid4())))

    # Act & Assert
    with pytest.raises(PackageError, match="does not match"):
        await download_package(entry, service)
    path.unlink()
    with pytest.raises(LibraryError, match="404"):
        await download_package(entry, service)


def test_broken_entries_are_skipped_and_counted(repository: Path):
    # Arrange
    payload = json.loads((repository / "card-library.json").read_text(encoding="utf-8"))
    good = payload["packages"][0]
    other = {**good, "id": str(uuid.uuid4())}
    payload["packages"] += [
        good,
        {**other, "files": ["talewyrd.json", "../secret"]},
        {**other, "slug": "../up"},
        {**other, "id": "no-uuid"},
        "text",
    ]

    # Act
    library = parse_card_library(payload)

    # Assert
    assert len(library.packages) == 2 and library.skipped == 5


def test_check_finds_outdated_missing_and_unused_files(repository: Path):
    # Arrange
    assert script.main(["check", str(repository), "--strict"]) == 0
    deck = repository / "decks/harbor-smugglers"
    (deck / "assets/extra.png").write_bytes(_image().data)
    manifest = json.loads((deck / "talewyrd.json").read_text(encoding="utf-8"))
    manifest["package"]["release"] = "2.0.0"
    (deck / "talewyrd.json").write_text(json.dumps(manifest), encoding="utf-8")

    # Act & Assert
    report, count = script.check_library(repository)
    assert count == 2
    assert report.errors == ["harbor-smugglers: entry is outdated; run build"]
    assert "unused file 'assets/extra.png'" in report.warnings[0]
    script.build_library(repository)
    assert script.check_library(repository)[0].errors == []
    (deck / "assets/cover.png").unlink()
    assert "assets/cover.png" in script.check_library(repository)[0].errors[0]


def test_unpack_updates_a_known_package_in_its_folder(repository: Path, tmp_path: Path):
    # Arrange
    newer = _archive(tmp_path, _package(title="Renamed", release="1.1.0"), "new.deckz")

    # Act & Assert
    with pytest.raises(LibraryBuildError, match="--overwrite"):
        script.unpack_packages(repository, [newer])
    assert script.unpack_packages(repository, [newer], overwrite=True) == ["decks/harbor-smugglers"]
    document, _ = script.build_library(repository)
    assert document["name"] == "Test cards"
    assert (document["packages"][0]["title"], document["packages"][0]["version"]) == (
        "Renamed",
        "1.1.0",
    )


async def _enable(*, talewyrd: bool = True, **values: Any) -> None:
    async with TestSessionLocal() as db:
        await seed_server_settings(db, game_settings={"talewyrd_enabled": talewyrd}, **values)
        await db.commit()


async def test_admin_saves_sources_and_the_csp_allows_them(auth_client: AsyncClient):
    # Arrange: the admin endpoints stay closed while TaleClash is switched off
    await _enable(talewyrd=False)
    assert (await auth_client.get(ADMIN)).status_code == 403
    await _enable()

    # Act
    payload = {
        "default_source_id": "server:club",
        "sources": [{"id": "club", "name": "Club", "url": "https://github.com/club/cards"}],
    }
    saved = await auth_client.put(ADMIN, json=payload)
    loaded = (await auth_client.get(ADMIN)).json()
    origins = (await auth_client.get("/api/adventures/library/image-origins")).json()["origins"]

    # Assert
    assert saved.status_code == 200, saved.text
    assert loaded["builtin"]["url"] == BASE
    assert loaded["sources"][0]["url"] == "https://raw.githubusercontent.com/club/cards/main"
    assert any(origin == "https://cards.example.org" for origin in origins)
    bad = await auth_client.put(ADMIN, json={**payload, "default_source_id": "server:gone"})
    assert bad.status_code == 422


async def test_source_test_reports_the_index(auth_client: AsyncClient, monkeypatch, repository):
    # Arrange
    await _enable(library_settings={"max_age_rating": 12})
    monkeypatch.setattr(settings_routes, "_make_service", lambda source: _service(repository))

    # Act
    result = await auth_client.post(f"{ADMIN}/test", json={"url": BASE})

    # Assert
    assert result.json() == {
        "name": "Test cards",
        "decks": 1,
        "card_packs": 1,
        "skipped": 0,
        "rating_hidden": 1,
    }
    assert catalog._CACHES == {}
    assert (
        await auth_client.post(f"{ADMIN}/test", json={"url": "http://x.org"})
    ).status_code == 422
    (repository / "card-library.json").unlink()
    failed = await auth_client.post(f"{ADMIN}/test", json={"url": BASE})
    assert failed.status_code == 502 and "404" in failed.json()["detail"]


@pytest.fixture
async def browser(auth_client: AsyncClient, monkeypatch, repository: Path) -> AsyncClient:
    """A signed-in player whose only card source is ``repository``."""
    await _enable(library_settings={"max_age_rating": 12})
    monkeypatch.setattr(
        source_access.CardSources,
        "service",
        lambda self, source_id: None if source_id == "server:gone" else _service(repository),
    )
    return auth_client


def _publish(root: Path, tmp_path: Path, package: LoadedPackage, kind: str = "deck") -> None:
    """Puts a newer version of a package into the repository and drops the cached index."""
    suffix = "deckz" if kind == "deck" else "cardz"
    archive = _archive(tmp_path, package, f"next.{suffix}")
    script.unpack_packages(root, [archive], overwrite=True)
    script.build_library(root)
    catalog._CACHES.clear()


async def _only_package(client: AsyncClient) -> dict[str, Any]:
    result = await client.get(f"{LIBRARY}/catalog")
    assert result.status_code == 200, result.text
    (package,) = result.json()["packages"]
    return package


async def _install(client: AsyncClient, package_id: str = DECK_ID) -> dict[str, Any]:
    result = await client.post(f"{LIBRARY}/install", json={"id": package_id})
    assert result.status_code == 200, result.text
    return result.json()


async def test_catalog_hides_packages_above_the_age_rating(browser: AsyncClient):
    # Act
    result = (await browser.get(f"{LIBRARY}/catalog")).json()
    sources = (await browser.get(f"{LIBRARY}/sources")).json()

    # Assert
    assert sources["default_source_id"] == "official"
    assert [item["title"] for item in result["packages"]] == ["Harbor Smugglers"]
    assert (result["rating_hidden"], result["max_age_rating"]) == (1, 12)
    package = result["packages"][0]
    assert package["cover_url"] == f"{BASE}/decks/harbor-smugglers/assets/cover.png"
    assert package["installed"] is False and package["deck_id"] is None
    assert "files" not in package


async def test_details_show_every_card_with_its_artwork(browser: AsyncClient):
    # Act
    result = (await browser.get(f"{LIBRARY}/package", params={"id": DECK_ID})).json()

    # Assert
    base, lantern = result["cards"]
    assert base["base"] is True and base["definition"]["id"] == BASE_CARD
    assert (lantern["count"], lantern["definition"]["name"]) == (2, "Harbor Lantern")
    assert lantern["definition"]["image_url"].startswith(f"{BASE}/decks/harbor-smugglers/assets/")
    assert result["deck"]["validation"]["total_cards"] == 3
    assert result["package"]["license"] == "CC BY 4.0"


async def test_install_asks_first_when_the_deck_is_not_playable(browser: AsyncClient):
    # Act: three cards are no legal quick deck
    answer = await _install(browser)
    before = (await browser.get("/api/decks")).json()["decks"]
    confirmed = await browser.post(f"/api/cards/import/{answer['plan']['import_id']}", json={})

    # Assert
    assert answer["result"] is None and before == []
    assert confirmed.status_code == 200, confirmed.text
    package = await _only_package(browser)
    assert package["installed"] is True and package["installed_version"] == "1.0.0"
    assert package["deck_id"] == confirmed.json()["deck_id"]
    cards = (await browser.get("/api/cards")).json()["cards"]
    origins = {c["definition"]["name"]: c["definition"]["origin"] for c in cards}
    assert origins["Harbor Lantern"] == "library"


async def test_card_pack_installs_at_once_and_updates(
    browser: AsyncClient, repository: Path, tmp_path: Path
):
    # Arrange
    pack_id = str(uuid.uuid4())
    pack = _package("cards", origin_id=pack_id, title="Lanterns")
    _publish(repository, tmp_path, pack, "cards")

    async def state() -> dict[str, Any]:
        packages = (await browser.get(f"{LIBRARY}/catalog")).json()["packages"]
        return next(item for item in packages if item["id"] == pack_id)

    # Act & Assert: nothing to decide
    assert (await state())["installed"] is False
    installed = await _install(browser, pack_id)
    assert installed["plan"] is None and installed["result"]["added"] == 1
    assert (await state())["installed"] is True

    # A new release with the same cards is done after one install.
    newer = _package("cards", origin_id=pack_id, title="Lanterns", release="1.1.0")
    _publish(repository, tmp_path, newer, "cards")
    assert (await state())["update_available"] is True
    assert (await _install(browser, pack_id))["result"]["kept"] == 1
    assert (await state())["update_available"] is False

    # A changed card is the player's decision.
    newer = _package("cards", origin_id=pack_id, title="Lanterns", release="1.2.0")
    newer.cards[0].card.might = 1
    _publish(repository, tmp_path, newer, "cards")
    answer = await _install(browser, pack_id)
    assert answer["plan"]["cards"][0]["status"] == "update"


async def test_library_requests_are_refused(browser: AsyncClient, repository: Path):
    # Arrange
    index = json.loads((repository / "card-library.json").read_text(encoding="utf-8"))
    adult = next(item["id"] for item in index["packages"] if item["age_rating"] == 18)

    async def install(**body: str) -> int:
        return (await browser.post(f"{LIBRARY}/install", json=body)).status_code

    # Act & Assert
    assert await install(id=adult) == 403
    assert await install(id=str(uuid.uuid4())) == 404
    assert await install(id=DECK_ID, source="server:gone") == 404
    assert (await browser.get(f"{LIBRARY}/package", params={"id": adult})).status_code == 403
    (repository / "decks/harbor-smugglers/talewyrd.json").unlink()
    assert await install(id=DECK_ID) == 502
    (repository / "card-library.json").unlink()
    refreshed = await browser.post(f"{LIBRARY}/refresh")
    assert refreshed.status_code == 200 and refreshed.json()["stale"] is True


async def test_a_manifest_rated_higher_than_listed_is_refused(
    browser: AsyncClient, repository: Path
):
    # Arrange
    path = repository / "decks/harbor-smugglers/talewyrd.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["package"]["age_rating"] = 18
    path.write_text(json.dumps(manifest), encoding="utf-8")

    # Act
    result = await browser.post(f"{LIBRARY}/install", json={"id": DECK_ID})

    # Assert
    assert result.status_code == 403


async def _confirmed_deck(client: AsyncClient) -> str:
    """Installs the demo deck and returns its id in the collection."""
    plan = (await _install(client))["plan"]
    confirmed = await client.post(f"/api/cards/import/{plan['import_id']}", json={})
    assert confirmed.status_code == 200, confirmed.text
    return confirmed.json()["deck_id"]


async def _updates(client: AsyncClient) -> dict[str, Any]:
    result = await client.get(f"{LIBRARY}/updates")
    assert result.status_code == 200, result.text
    return result.json()


async def test_updates_mark_decks_and_cards_of_packs(
    browser: AsyncClient, repository: Path, tmp_path: Path
):
    # Arrange
    pack_id = str(uuid.uuid4())
    other = str(uuid.uuid4())
    pack = _package("cards", origin_id=pack_id, title="Lanterns")
    pack.cards[0] = replace(pack.cards[0], origin_id=other)
    _publish(repository, tmp_path, pack, "cards")
    assert await _updates(browser) == {"decks": [], "cards": []}
    deck_id = await _confirmed_deck(browser)
    # Its card id is taken by the card of the deck, so the player has to confirm the new one.
    answer = await _install(browser, pack_id)
    if answer["plan"]:
        await browser.post(f"/api/cards/import/{answer['plan']['import_id']}", json={})
    assert await _updates(browser) == {"decks": [], "cards": []}

    # Act
    _publish(repository, tmp_path, _package(release="1.1.0"))
    newer = _package("cards", origin_id=pack_id, title="Lanterns", release="2.0.0")
    newer.cards[0] = replace(newer.cards[0], origin_id=other)
    _publish(repository, tmp_path, newer, "cards")
    before = await _updates(browser)
    async with TestSessionLocal() as db:  # changed before installed decks became read-only
        await db.execute(
            update(UserCardDeck).where(UserCardDeck.id == deck_id).values(name="My smugglers")
        )
        await db.commit()
    after = await _updates(browser)

    # Assert: the card of the deck is not listed on its own
    (deck,) = before["decks"]
    assert (deck["id"], deck["package_id"], deck["source_id"]) == (deck_id, DECK_ID, "official")
    assert (deck["installed_version"], deck["version"], deck["edited"]) == ("1.0.0", "1.1.0", False)
    assert [(c["id"], c["version"]) for c in before["cards"]] == [("HARBOR_LANTERN_2", "2.0.0")]
    assert after["decks"][0]["edited"] is True


async def test_a_source_that_does_not_answer_has_no_updates(browser: AsyncClient, repository: Path):
    # Arrange
    await _confirmed_deck(browser)
    (repository / "card-library.json").unlink()
    catalog._CACHES.clear()
    for copy in Path(settings.DATA_DIR).rglob("library_cache*.json"):
        copy.unlink()

    # Act & Assert
    assert await _updates(browser) == {"decks": [], "cards": []}


async def test_deleting_a_deck_can_remove_its_unused_cards(browser: AsyncClient):
    # Arrange
    deck_id = await _confirmed_deck(browser)

    async def own_cards() -> list[dict[str, Any]]:
        cards = (await browser.get("/api/cards")).json()["cards"]
        return [card for card in cards if not card["readonly"]]

    async def unused(target: str) -> list[str]:
        result = await browser.get(f"/api/decks/{target}/unused-cards")
        return [card["id"] for card in result.json()["cards"]]

    second = {"name": "Second", "cards": [{"card_id": "HARBOR_LANTERN", "count": 1}]}
    second_id = (await browser.post("/api/decks", json=second)).json()["id"]

    # Act & Assert: a card that another deck uses stays
    assert await unused(deck_id) == []
    url = f"/api/decks/{deck_id}"
    assert (await browser.delete(url, params={"remove_cards": True})).status_code == 204
    (card,) = await own_cards()
    art = Path(settings.DATA_DIR) / card["definition"]["image_url"].removeprefix("/data/")
    assert art.is_file()

    # Now nothing else uses it.
    assert await unused(second_id) == ["HARBOR_LANTERN"]
    url = f"/api/decks/{second_id}"
    assert (await browser.delete(url, params={"remove_cards": True})).status_code == 204
    assert await own_cards() == [] and not art.exists()
    assert (await browser.get(f"{url}/unused-cards")).status_code == 404


async def test_a_changed_card_is_never_an_unused_card(browser: AsyncClient):
    # Arrange
    deck_id = await _confirmed_deck(browser)
    async with TestSessionLocal() as db:
        user_id = await db.scalar(select(UserCard.user_id))
    await edit_installed_card(user_id, might=3)

    # Act & Assert
    result = await browser.get(f"/api/decks/{deck_id}/unused-cards")
    assert result.json() == {"cards": []}
