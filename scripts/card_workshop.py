#!/usr/bin/env python3
"""Design Talewyrd cards and decks in one JSON file: check, simulate, pack and install them.

The source format is described in ``.claude/skills/taleweaver-card-creator/SKILL.md``. Everything
except ``install`` works offline, without a server or database.

Usage:
  python scripts/card_workshop.py catalog [--kind FIGHTER] [--max-cost 3] [--search heal]
  python scripts/card_workshop.py check <source.json>
  python scripts/card_workshop.py simulate <source.json> [--games 20]
  python scripts/card_workshop.py pack <source.json> --output <dir> [--cards-only]
  python scripts/card_workshop.py install <file.deckz|file.cardz> [--confirm] [--art simple]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from dataclasses import dataclass
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.content_rating import AGE_RATINGS
from backend.engine.cards.base_set import BASE_SET_CARDS, STARTER_DECKS
from backend.engine.cards.card_lint import card_findings
from backend.engine.cards.models import (
    MAX_SACRIFICE_DICE,
    AiStyle,
    CardDefinition,
    CardKind,
    DeckDefinition,
    DuelSide,
)
from backend.engine.cards.packages.reader import read_package
from backend.engine.cards.packages.schema import SUFFIXES, PackageError
from backend.engine.cards.packages.source import (
    PackageSource,
    assign_origin_ids,
    cards_to_package,
    deck_definition,
    deck_to_package,
    parse_source,
    source_cards,
)
from backend.engine.cards.packages.writer import write_package
from backend.engine.cards.rules_text import evaluate_card_budget
from backend.engine.cards.simulator import simulate_match
from backend.engine.cards.validation import validate_deck
from scripts.adventure_api import (
    DEFAULT_API_URL,
    ApiError,
    _authenticate,
    _error_detail,
    _load_repo_dotenv,
)
from scripts.library_build_support import CheckReport, print_report, slugify

FAIR_WIN_RATE = (42, 58)
MIN_FIGHTER_SHARE = 0.4
ART_POLL_SECONDS = 3
ART_TIMEOUT_SECONDS = 1800


def _load(path: Path) -> PackageSource:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise PackageError(f"{path.name} is not valid JSON: {exc}") from exc
    return parse_source(raw)


def _card_line(card: CardDefinition) -> str:
    stats = f"{card.might}/{card.endurance}" if card.kind is CardKind.FIGHTER else "-"
    budget = evaluate_card_budget(card)
    return (
        f"{card.id:<24} {card.kind.value:<8} {card.cost} {stats:<6} {card.rarity.value:<10}"
        f"{budget.used:>5.1f}/{budget.budget:<5.1f} {budget.power:>4} {card.name}: {card.rules_text or '-'}"
    )


# --- catalog -----------------------------------------------------------------------


def _run_catalog(args: argparse.Namespace) -> int:
    needle = args.search.lower()
    found = [
        card
        for card in BASE_SET_CARDS.values()
        if (not args.kind or card.kind.value == args.kind)
        and card.cost <= args.max_cost
        and needle in f"{card.name} {card.rules_text}".lower()
    ]
    for card in sorted(found, key=lambda card: (card.kind.value, card.cost, card.name)):
        print(_card_line(card))
    print(
        f"{len(found)} base card(s). Columns: id, kind, cost, might/endurance, rarity, points, power."
    )
    return 0


# --- check -------------------------------------------------------------------------


def _budget_share(card: CardDefinition) -> float:
    budget = evaluate_card_budget(card)
    return budget.used / budget.budget


def _base_shares(kind: CardKind) -> tuple[float, float]:
    """Budget use of the base cards: tricks and seals stay far below what fighters use."""
    shares = [_budget_share(card) for card in BASE_SET_CARDS.values() if card.kind is kind]
    return min(shares), max(shares)


def _check_card(card: CardDefinition, report: CheckReport) -> None:
    report.errors += [f"{card.id}: {finding}" for finding in card_findings(card)]
    low, high = _base_shares(card.kind)
    share = _budget_share(card)
    if share < low or share > high:
        word = "weaker" if share < low else "stronger"
        report.warnings.append(
            f"{card.id}: {word} for its cost than every base {card.kind.value.lower()} "
            f"({share:.0%} of its budget, base cards use {low:.0%} to {high:.0%})"
        )
    price = card.dice_price
    if price and price.die_exact and price.count == MAX_SACRIFICE_DICE:
        report.warnings.append(
            f"{card.id}: its dice price is hardly ever rolled with the usual three six-sided dice"
        )
    if not card.image_prompt:
        report.warnings.append(f"{card.id}: no image_prompt for the artwork")
    if not card.flavor:
        report.warnings.append(f"{card.id}: no flavor text")


def _check_deck(
    deck: DeckDefinition, catalog: dict[str, CardDefinition], report: CheckReport
) -> None:
    result = validate_deck(deck, catalog)
    report.errors += [f"{deck.name}: {error}" for error in result.errors]
    curve = " ".join(f"{cost}:{count}" for cost, count in result.cost_curve.items() if count)
    print(f"{deck.name} [{deck.variant.value}] {result.total_cards} cards, curve {curve}")
    print(f"  kinds {result.kind_counts}, rarities {result.rarity_counts}")
    if result.kind_counts["FIGHTER"] < result.total_cards * MIN_FIGHTER_SHARE:
        report.warnings.append(f"{deck.name}: few fighters, the paths will often be empty")


def _check_package(source: PackageSource, report: CheckReport) -> None:
    if not source.package.license:
        report.warnings.append("package: no license; nobody may share or reuse the content")
    if source.package.age_rating not in AGE_RATINGS:
        report.warnings.append(f"package: age_rating must be one of {AGE_RATINGS} to be listed")
    names = Counter(card.name.lower() for card in source.cards)
    base_names = {card.name.lower() for card in BASE_SET_CARDS.values()}
    for name, count in names.items():
        if count > 1 or name in base_names:
            report.warnings.append(f"card name '{name}' is used more than once")
    used = {card_id for deck in source.decks for card_id in deck.cards}
    unused = [card.id for card in source.cards if card.id not in used]
    if source.decks and unused:
        report.warnings.append(f"own cards in no deck: {', '.join(unused)}")


def check_source(source: PackageSource) -> CheckReport:
    report = CheckReport()
    own = source_cards(source)
    for card in own.values():
        print(_card_line(card))
        _check_card(card, report)
    for deck in source.decks:
        _check_deck(deck_definition(deck), BASE_SET_CARDS | own, report)
    _check_package(source, report)
    return report


def _run_check(args: argparse.Namespace) -> int:
    report = check_source(_load(args.source))
    print_report(report)
    print(f"{len(report.errors)} error(s), {len(report.warnings)} warning(s).")
    return 1 if report.errors else 0


# --- simulate ----------------------------------------------------------------------


@dataclass(frozen=True)
class _Game:
    deck: DeckDefinition
    rival: DeckDefinition
    deck_first: bool
    catalog: dict[str, CardDefinition]
    seed: int


def _style(deck: DeckDefinition) -> AiStyle:
    return AiStyle(deck.style) if deck.style else AiStyle.AGGRESSIVE


def _play(game: _Game) -> tuple[str, str, bool, int]:
    first, second = (game.deck, game.rival) if game.deck_first else (game.rival, game.deck)
    result = simulate_match(
        first,
        second,
        style_a=_style(first),
        style_b=_style(second),
        variant=game.deck.variant,
        seed=game.seed,
        catalog=game.catalog,
    )
    own_side = DuelSide.PLAYER if game.deck_first else DuelSide.OPPONENT
    return game.deck.name, game.rival.name, result.winner is own_side, result.rounds


def _games(source: PackageSource, count: int) -> list[_Game]:
    """Every deck against every starter of its variant, each side going first equally often."""
    catalog = BASE_SET_CARDS | source_cards(source)
    games = []
    for deck in map(deck_definition, source.decks):
        errors = validate_deck(deck, catalog).errors
        if errors:
            raise PackageError(f"{deck.name}: {' '.join(errors)}")
        rivals = [rival for rival in STARTER_DECKS.values() if rival.variant is deck.variant]
        games += [
            _Game(deck, rival, number % 2 == 0, catalog, index * 100_000 + number)
            for index, rival in enumerate(rivals)
            for number in range(count)
        ]
    return games


def _run_simulate(args: argparse.Namespace) -> int:
    source = _load(args.source)
    if not source.decks:
        raise PackageError("The source has no decks to simulate.")
    with Pool(max(1, (os.cpu_count() or 2) - 2)) as pool:
        played = pool.map(_play, _games(source, args.games), chunksize=2)
    for deck in source.decks:
        rows = [row for row in played if row[0] == deck.name]
        rate = 100 * sum(row[2] for row in rows) / len(rows)
        low, high = FAIR_WIN_RATE
        verdict = "too weak" if rate < low else "too strong" if rate > high else "fair"
        rounds = sum(row[3] for row in rows) / len(rows)
        print(f"{deck.name}: {rate:.0f}% wins in {len(rows)} games, {rounds:.1f} rounds: {verdict}")
        for rival in dict.fromkeys(row[1] for row in rows):
            wins = [row[2] for row in rows if row[1] == rival]
            print(f"  vs {rival:<28} {100 * sum(wins) / len(wins):>4.0f}%")
    return 0


# --- pack --------------------------------------------------------------------------


def _keep_origin_ids(path: Path, source: PackageSource) -> None:
    """Writes new ids into the author's file and leaves the rest of it as it is."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["package"]["origin_id"] = str(source.package.origin_id)
    pairs = [*zip(raw.get("cards", []), source.cards, strict=True)]
    pairs += [*zip(raw.get("decks", []), source.decks, strict=True)]
    for entry, item in pairs:
        entry["origin_id"] = str(item.origin_id)
    path.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def pack_source(path: Path, output: Path, *, cards_only: bool = False) -> list[Path]:
    """One ``.deckz`` per deck, or a ``.cardz`` with all own cards."""
    source = _load(path)
    report = check_source(source)
    print_report(report)
    if report.errors:
        raise PackageError("Fix the errors before packing.")
    if assign_origin_ids(source):
        _keep_origin_ids(path, source)
    folder = path.resolve().parent
    if cards_only or not source.decks:
        packages = [cards_to_package(source, folder)]
    else:
        packages = [deck_to_package(source, deck, folder) for deck in source.decks]
    output.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for package in packages:
        name = (slugify(package.info.title) or "talewyrd") + SUFFIXES[package.kind]
        data = write_package(package)
        read_package(data, name)
        target = output / name
        if target in written:
            raise PackageError(f"Two decks would be written to {name}. Give them other names.")
        target.write_bytes(data)
        written.append(target)
    return written


def _run_pack(args: argparse.Namespace) -> int:
    for path in pack_source(args.source, args.output, cards_only=args.cards_only):
        print(f"Wrote {path}")
    return 0


# --- install -----------------------------------------------------------------------


def _call(client: httpx.Client, method: str, url: str, **kwargs: Any) -> Any:
    response = client.request(method, url, **kwargs)
    if response.is_error:
        raise ApiError(f"{url} failed ({response.status_code}): {_error_detail(response)}")
    return response.json()


def _draw_art(client: httpx.Client, names: set[str], style: str | None, quality: str) -> int:
    """Draws the missing artwork of the installed own cards with the server's image model."""
    cards = _call(client, "GET", "/api/cards")["cards"]
    missing = [
        card["id"]
        for card in cards
        if not card["readonly"]
        and card["definition"]["name"] in names
        and not card["definition"]["image_url"]
    ]
    if not missing:
        print("No artwork is missing.")
        return 0
    payload = {"card_ids": missing, "image_style": style, "quality": quality}
    job = _call(client, "POST", "/api/cards/generate-images", json=payload)["job"]
    deadline = time.monotonic() + ART_TIMEOUT_SECONDS
    while job["status"] == "running" and time.monotonic() < deadline:
        time.sleep(ART_POLL_SECONDS)
        job = _call(client, "GET", "/api/cards/generate-images/status")["job"]
    print(f"Artwork {job['status']}: {job['completed']} of {job['total']}, {job['failed']} failed.")
    return 0 if job["status"] == "completed" and not job["failed"] else 1


def _run_install(args: argparse.Namespace) -> int:
    _load_repo_dotenv()
    url = (args.url or os.environ.get("TW_API_URL") or DEFAULT_API_URL).rstrip("/")
    env = os.environ
    with httpx.Client(base_url=url, timeout=60.0) as client:
        _authenticate(client, env.get("TW_TOKEN"), env.get("TW_USERNAME"), env.get("TW_PASSWORD"))
        upload = {"file": (args.package.name, args.package.read_bytes(), "application/zip")}
        preview = _call(client, "POST", "/api/cards/import/preview", files=upload)
        for item in [*preview["cards"], *([preview["deck"]] if preview["deck"] else [])]:
            name = item["definition"]["name"] if "definition" in item else item["name"]
            print(f"  {name}: {item['status']} -> {item['default']}")
        for warning in preview["warnings"]:
            print(f"WARNING: {warning}")
        if not args.confirm:
            print("Nothing was changed. Run again with --confirm to install.")
            return 0
        result = _call(client, "POST", f"/api/cards/import/{preview['import_id']}", json={})
        print(f"Installed: {json.dumps(result)}")
        if not args.art:
            return 0
        names = {item["definition"]["name"] for item in preview["cards"]}
        return _draw_art(client, names, args.art_style, args.art)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Design, check and pack Talewyrd cards and decks.")
    commands = parser.add_subparsers(dest="command", required=True)
    catalog = commands.add_parser("catalog", help="List the base cards every deck may use")
    catalog.add_argument("--kind", choices=[kind.value for kind in CardKind])
    catalog.add_argument("--max-cost", type=int, default=7)
    catalog.add_argument("--search", default="", help="Text in the name or rules text")
    check = commands.add_parser("check", help="Check cards, budgets and decks")
    simulate = commands.add_parser("simulate", help="Play every deck against the starter decks")
    pack = commands.add_parser("pack", help="Write .deckz / .cardz files")
    for command in (check, simulate, pack):
        command.add_argument("source", type=Path, help="JSON source file")
    simulate.add_argument("--games", type=int, default=20, help="Games per starter deck")
    pack.add_argument("--output", type=Path, required=True, help="Target folder")
    pack.add_argument("--cards-only", action="store_true", help="Write one .cardz, no decks")
    install = commands.add_parser("install", help="Import a package into your own account")
    install.add_argument("package", type=Path, help=".deckz or .cardz file")
    install.add_argument("--confirm", action="store_true", help="Import instead of only previewing")
    install.add_argument("--art", choices=["simple", "advanced"], help="Draw missing artwork")
    install.add_argument("--art-style", help="Image style of the server's catalog")
    install.add_argument("--url", help="Server URL (default: TW_API_URL)")
    return parser.parse_args(argv)


_COMMANDS = {
    "catalog": _run_catalog,
    "check": _run_check,
    "simulate": _run_simulate,
    "pack": _run_pack,
    "install": _run_install,
}


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        return _COMMANDS[args.command](args)
    except (PackageError, ApiError, httpx.HTTPError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
