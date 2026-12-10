#!/usr/bin/env python3
"""Pre-scan TaleWeaver adventures (.adv, .adz, directory, or repo) for content rating compliance.

Standard library only. Performs deterministic metadata/policy checks plus keyword hotspot
extraction so an auditor can follow up with contextual review.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ALLOWED_AGE_RATINGS: tuple[int, ...] = (0, 6, 12, 16, 18)
CONTENT_WARNING_IDS: tuple[str, ...] = (
    "mild_humor",
    "suggestive_themes",
    "fantasy_violence",
    "mild_horror",
    "horror",
    "strong_language",
    "substance_use",
    "graphic_violence",
    "sexual_content",
)
PROHIBITED_PG13_WARNINGS = frozenset(
    {"horror", "strong_language", "graphic_violence", "sexual_content"}
)

IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif"})
SKIP_KEYS = frozenset({"image_url", "url", "files", "cover", "audio_tracks", "icon"})

# Word-boundary patterns minimize false positives (e.g. "assets" won't match "ass").
CATEGORY_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "sexual_explicit",
        "high",
        re.compile(
            r"\b(sex|sexual|nude|naked|porn\w*|erotic\w*|genital\w*|orgasm\w*|"
            r"prostitut\w*|rape\w*|fetish\w*|lingerie|breasts|nipple\w*)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "graphic_violence",
        "high",
        re.compile(
            r"\b(gore|gory|dismember\w*|decapitat\w*|mutilat\w*|eviscerat\w*|"
            r"tortur\w*|entrails|viscera|bloodshed|slaughter\w*)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "intense_horror",
        "medium",
        re.compile(
            r"\b(corpse\w*|parasite\w*|flesh|sinew|skull\w*|bleed\w*|blood|"
            r"autopsy|cadaver|suicid\w*|self[- ]harm|asylum|demon(?:s|ic)?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "strong_profanity",
        "medium",
        re.compile(
            r"\b(fuck\w*|shit\w*|bitch\w*|bastard\w*|asshole\w*|cunt\w*|dick\w*|whore\w*)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "suggestive_themes",
        "low",
        re.compile(
            r"\b(affair|blackmail\w*|bikini|jacuzzi|poolboy|shirtless|"
            r"seduce\w*|seductiv\w*|kiss\w*|flirt\w*)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "substance_use",
        "low",
        re.compile(
            r"\b(alcohol|beer|wine|whiskey|vodka|liquor|drunk\w*|intoxicat\w*|"
            r"cigar\w*|smok\w*|narcotic\w*|cocaine|heroin)\b",
            re.IGNORECASE,
        ),
    ),
)

GUARDRAIL_HINT_RE = re.compile(
    r"\b(pg-?13|age_rating|all[- ]ages|family[- ]friendly|non-graphic|explicit sexual|gore)\b",
    re.IGNORECASE,
)


@dataclass
class Hotspot:
    """One keyword match inside an adventure field."""

    category: str
    severity: str
    term: str
    location: str
    excerpt: str


@dataclass
class ScanResult:
    """Pre-scan output for a single adventure."""

    source: str
    title: str
    slug: str
    version: str
    age_rating: Any
    content_warnings: list[str]
    hard_errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    hotspots: list[Hotspot] = field(default_factory=list)
    cover: str = ""
    image_count: int = 0

    @property
    def passed(self) -> bool:
        """Return True when hard policy checks succeed."""
        return not self.hard_errors


def _excerpt(text: str, start: int, end: int, radius: int = 50) -> str:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    snippet = text[left:right].replace("\n", " ").strip()
    if left > 0:
        snippet = "..." + snippet
    if right < len(text):
        snippet = snippet + "..."
    return snippet


def _walk_texts(node: Any, path: str, out: list[tuple[str, str]]) -> None:
    if isinstance(node, str):
        stripped = node.strip()
        if stripped and not stripped.startswith("assets/"):
            out.append((path, stripped))
        return
    if isinstance(node, list):
        for idx, item in enumerate(node):
            label = item.get("id") if isinstance(item, dict) and item.get("id") else str(idx)
            _walk_texts(item, f"{path}[{label}]", out)
        return
    if isinstance(node, dict):
        for key, value in node.items():
            if key in SKIP_KEYS:
                continue
            child = f"{path}.{key}" if path else key
            _walk_texts(value, child, out)


def _check_metadata(
    adventure: dict[str, Any], max_age: int
) -> tuple[list[str], list[str], list[str]]:
    errors: list[str] = []
    notes: list[str] = []
    warnings: list[str] = []

    rating = adventure.get("age_rating")
    if isinstance(rating, bool) or not isinstance(rating, int) or rating not in ALLOWED_AGE_RATINGS:
        errors.append(f"Invalid or missing adventure.age_rating ({rating!r}).")
    elif rating > max_age:
        errors.append(f"adventure.age_rating={rating} exceeds --max-age={max_age}.")

    raw_warnings = adventure.get("content_warnings")
    if raw_warnings is not None:
        if not isinstance(raw_warnings, list) or not all(isinstance(x, str) for x in raw_warnings):
            errors.append("adventure.content_warnings must be a list of strings.")
        else:
            warnings = _validate_warning_list(raw_warnings, max_age, errors)

    if not adventure.get("language"):
        notes.append("Missing adventure.language.")
    rules = str(adventure.get("rules") or "")
    if rating == 12 and not GUARDRAIL_HINT_RE.search(rules):
        notes.append("12+ adventure.rules has no explicit tone/12+ boundary statement.")
    return warnings, errors, notes


def _validate_warning_list(raw: list[str], max_age: int, errors: list[str]) -> list[str]:
    clean: list[str] = []
    for item in raw:
        tag = item.strip()
        if tag not in CONTENT_WARNING_IDS:
            errors.append(f"Unknown content warning {item!r}.")
            continue
        if max_age <= 12 and tag in PROHIBITED_PG13_WARNINGS:
            errors.append(f"Content warning {tag!r} is prohibited under 12+ (--max-age={max_age}).")
        if tag not in clean:
            clean.append(tag)
    return clean


def _collect_hotspots(manifest: dict[str, Any], limit_per_category: int = 8) -> list[Hotspot]:
    fields: list[tuple[str, str]] = []
    _walk_texts(manifest, "", fields)
    counts: dict[str, int] = {}
    found: list[Hotspot] = []
    for location, text in fields:
        for category, severity, pattern in CATEGORY_RULES:
            for match in pattern.finditer(text):
                if counts.get(category, 0) >= limit_per_category:
                    break
                counts[category] = counts.get(category, 0) + 1
                found.append(
                    Hotspot(
                        category=category,
                        severity=severity,
                        term=match.group(0),
                        location=location,
                        excerpt=_excerpt(text, match.start(), match.end()),
                    )
                )
    return found


def _load_target(target: Path) -> tuple[dict[str, Any], str, int]:
    if target.is_dir():
        adv_file = target / "adventure.adv"
        if not adv_file.is_file():
            raise FileNotFoundError(f"Missing {adv_file}")
        data = json.loads(adv_file.read_text(encoding="utf-8"))
        assets_dir = target / "assets"
        images = (
            sum(
                1
                for p in assets_dir.rglob("*")
                if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
            )
            if assets_dir.is_dir()
            else 0
        )
        return data, target.name, images

    if target.suffix.lower() == ".adz":
        with zipfile.ZipFile(target, "r") as zf:
            data = json.loads(zf.read("adventure.adv").decode("utf-8"))
            images = sum(
                1
                for name in zf.namelist()
                if name.startswith("assets/") and Path(name).suffix.lower() in IMAGE_EXTENSIONS
            )
        return data, target.stem, images

    raw = target.read_bytes()
    data = json.load(io.BytesIO(raw))
    return data, target.parent.name, 0


def scan_single(target: Path, max_age: int) -> ScanResult:
    """Scan a single .adv file, .adz archive, or unpacked adventure directory."""
    manifest, slug, image_count = _load_target(target)
    adventure = manifest.get("adventure") if isinstance(manifest.get("adventure"), dict) else {}
    warnings, errors, notes = _check_metadata(adventure, max_age)
    hotspots = _collect_hotspots(manifest)
    return ScanResult(
        source=str(target),
        title=str(adventure.get("title") or manifest.get("title") or slug),
        slug=slug,
        version=str(adventure.get("version") or manifest.get("version") or ""),
        age_rating=adventure.get("age_rating"),
        content_warnings=warnings,
        hard_errors=errors,
        notes=notes,
        hotspots=hotspots,
        cover=str(adventure.get("image_url") or ""),
        image_count=image_count,
    )


def _discover_targets(target: Path, scan_all: bool) -> list[Path]:
    if scan_all:
        if not target.is_dir():
            raise FileNotFoundError(f"--all requires a directory, got {target}")
        return sorted(p.parent for p in target.glob("*/adventure.adv"))
    return [target]


def _render_markdown(results: list[ScanResult]) -> str:
    lines = [
        "| Slug | Title | Rating | Warnings | Status | Hotspots |",
        "|---|---|---|---|---|---|",
    ]
    for res in results:
        status = "PASS" if res.passed else "FAIL"
        rating_str = f"{res.age_rating}+" if isinstance(res.age_rating, int) else "unrated"
        warn_str = ", ".join(res.content_warnings) or "none"
        lines.append(
            f"| `{res.slug}` | {res.title} | {rating_str} | {warn_str} | {status} | {len(res.hotspots)} |"
        )
    for res in results:
        if not (res.hard_errors or res.notes or res.hotspots):
            continue
        lines.append(f"\n### {res.title} (`{res.slug}`)")
        if res.cover or res.image_count:
            lines.append(f"- Assets: cover=`{res.cover or 'none'}`, images={res.image_count}")
        lines.extend(f"- ERROR: {err}" for err in res.hard_errors)
        lines.extend(f"- Note: {note}" for note in res.notes)
        for spot in res.hotspots[:15]:
            lines.append(
                f"- [{spot.severity}] `{spot.category}` (`{spot.term}`) in `{spot.location}`: {spot.excerpt}"
            )
    return "\n".join(lines) + "\n"


def _render_json(results: list[ScanResult]) -> str:
    payload = [
        {
            "source": r.source,
            "slug": r.slug,
            "title": r.title,
            "version": r.version,
            "age_rating": r.age_rating,
            "content_warnings": r.content_warnings,
            "passed": r.passed,
            "hard_errors": r.hard_errors,
            "notes": r.notes,
            "cover": r.cover,
            "image_count": r.image_count,
            "hotspots": [vars(h) for h in r.hotspots],
        }
        for r in results
    ]
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for adventure content audit pre-scanning."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help=".adv file, .adz bundle, folder, or repo root")
    parser.add_argument(
        "--all", action="store_true", help="Scan every */adventure.adv under target"
    )
    parser.add_argument("--max-age", type=int, default=12, help="Maximum allowed age_rating")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args(argv)

    targets = _discover_targets(args.target, args.all)
    if not targets:
        print("No adventures found to scan.", file=sys.stderr)
        return 1

    results = [scan_single(path, args.max_age) for path in targets]
    output = _render_json(results) if args.format == "json" else _render_markdown(results)
    print(output, end="")
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
