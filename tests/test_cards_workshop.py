"""The card workshop: source file -> checks -> packages the importer accepts."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.card_lint import card_findings, dead_ability_reason
from backend.engine.cards.models import AbilityBlock, CardKind, DicePrice
from backend.engine.cards.packages.reader import read_package
from backend.engine.cards.packages.schema import PackageError
from backend.engine.cards.packages.source import parse_source
from scripts import card_workshop

EXAMPLE = Path(".claude/skills/taleweaver-card-creator/example.json")


@pytest.fixture
def raw() -> dict:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def _write(folder: Path, raw: dict) -> Path:
    path = folder / "source.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    return path


def test_skill_example_has_no_findings(raw):
    report = card_workshop.check_source(parse_source(raw))

    assert report.errors == []
    assert report.warnings == []


def test_a_dice_price_above_six_is_reported():
    card = next(card for card in BASE_SET_CARDS.values() if card.dice_price is not None)
    price = DicePrice(count=1, die_exact=7)
    findings = card_findings(card.model_copy(update={"dice_price": price}))
    assert any("never be paid" in finding for finding in findings)


def test_no_base_card_has_a_dead_ability():
    assert {card.id: card_findings(card) for card in BASE_SET_CARDS.values()} == {
        card_id: [] for card_id in BASE_SET_CARDS
    }


@pytest.mark.parametrize(
    ("kind", "block"),
    [
        ("TRICK", {"trigger": "ON_TURN_START", "effect": "DRAW", "target": "SELF_VITALITY"}),
        ("SEAL", {"trigger": "ON_ATTACK", "effect": "DRAW", "target": "SELF_VITALITY"}),
        ("TRICK", {"trigger": "ON_PLAY", "effect": "DAMAGE", "target": "OPPOSITE_FIGHTER"}),
        ("FIGHTER", {"trigger": "ON_PLAY", "effect": "HEAL", "target": "ENEMY_VITALITY"}),
        ("FIGHTER", {"trigger": "ON_PLAY", "effect": "DRAW", "target": "SELF", "die_min": 4}),
        ("FIGHTER", {"trigger": "ON_ATTACK", "effect": "DRAW", "target": "SELF", "die_min": 7}),
    ],
)
def test_dead_abilities_are_found(kind, block):
    ability = AbilityBlock.model_validate({"amount": 1, **block})

    assert dead_ability_reason(CardKind(kind), ability)


def test_pack_writes_an_importable_deck_and_keeps_its_identity(tmp_path, raw):
    path = _write(tmp_path, raw)

    first = card_workshop.pack_source(path, tmp_path / "out")
    package = read_package(first[0].read_bytes(), first[0].name)
    second = card_workshop.pack_source(path, tmp_path / "out")
    again = read_package(second[0].read_bytes(), second[0].name)

    assert first[0].suffix == ".deckz"
    assert package.info.title == "Saltfog Smugglers"
    assert {item.card.id for item in package.cards} == {
        "FOG_RUNNER",
        "HARBOR_LANTERN",
        "HIDDEN_CARGO",
    }
    assert all(item.card.license == "CC BY 4.0" for item in package.cards)
    assert {entry.card_id for entry in package.deck.cards if entry.base} <= set(BASE_SET_CARDS)
    assert again.info.origin_id == package.info.origin_id
    assert [i.origin_id for i in again.cards] == [i.origin_id for i in package.cards]


def test_cards_only_packs_a_card_package(tmp_path, raw):
    path = _write(tmp_path, raw)

    written = card_workshop.pack_source(path, tmp_path / "out", cards_only=True)

    assert [file.suffix for file in written] == [".cardz"]
    assert len(read_package(written[0].read_bytes(), written[0].name).cards) == 3


def test_invalid_deck_is_not_packed(tmp_path, raw):
    raw["decks"][0]["cards"]["FOG_RUNNER"] = 1

    with pytest.raises(PackageError, match="errors"):
        card_workshop.pack_source(_write(tmp_path, raw), tmp_path / "out")

    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda raw: raw["cards"][0].update(migth=3), "migth"),
        (lambda raw: raw["cards"][1]["abilities"][0].update(die_mn=3), "die_mn"),
        (lambda raw: raw["cards"][0].update(id="ASH_SCOUT"), "base card"),
        (lambda raw: raw["cards"].append(copy.deepcopy(raw["cards"][0])), "twice"),
    ],
)
def test_mistakes_in_the_source_are_errors(raw, change, message):
    change(raw)

    with pytest.raises(PackageError, match=message):
        parse_source(raw)


def test_images_outside_the_source_folder_are_refused(tmp_path, raw):
    folder = tmp_path / "pack"
    folder.mkdir()
    (tmp_path / "secret.png").write_bytes(b"x")
    raw["cards"][0]["image"] = "../secret.png"

    with pytest.raises(PackageError, match="next to the source"):
        card_workshop.pack_source(_write(folder, raw), tmp_path / "out")


def test_simulation_knows_the_own_cards(raw):
    games = card_workshop._games(parse_source(raw), 2)

    deck, rival, _, rounds = card_workshop._play(games[0])

    assert len(games) == 10
    assert {game.deck_first for game in games} == {True, False}
    assert deck == "Saltfog Smugglers"
    assert rival != deck
    assert rounds > 0
