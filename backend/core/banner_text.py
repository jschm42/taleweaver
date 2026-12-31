"""The corner banner of an adventure: a short note such as "In development" on its portal card."""

from __future__ import annotations

from typing import Any, Optional

BANNER_TEXT_MAX_LENGTH = 20


def _single_line(value: Any) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def normalize_banner_text(value: Any) -> Optional[str]:
    """Imported text on one line, clipped to the limit; None when nothing is left."""
    return _single_line(value)[:BANNER_TEXT_MAX_LENGTH].strip() or None


def require_banner_text(value: Any) -> Optional[str]:
    """Editor input: empty removes the banner, a longer text is an error."""
    text = _single_line(value)
    if len(text) > BANNER_TEXT_MAX_LENGTH:
        raise ValueError(f"banner_text must be at most {BANNER_TEXT_MAX_LENGTH} characters")
    return text or None


def manifest_banner_text(manifest: dict[str, Any]) -> Optional[str]:
    """Read ``banner_text`` from ``manifest['adventure']`` or the top level."""
    adventure = manifest.get("adventure")
    block = adventure if isinstance(adventure, dict) else {}
    return normalize_banner_text(block.get("banner_text") or manifest.get("banner_text"))
