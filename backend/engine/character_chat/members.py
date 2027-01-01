"""Cast member snapshots, live sheet refresh, and title helpers."""

from __future__ import annotations

from typing import Any

from backend.engine.characters.persona import character_persona_summary

MIN_CHAT_MEMBERS = 1
MAX_CHAT_MEMBERS = 5
DEFAULT_UI_SKIN = "classic"
MAX_TITLE_CHARS = 200


def _member_voice(sheet: dict[str, Any]) -> str | None:
    voice = sheet.get("voice")
    if not isinstance(voice, str):
        return None
    cleaned = voice.strip()
    return cleaned or None


def build_member_snapshot(character: Any, key: str) -> dict[str, Any]:
    """Build a JSON-serializable member entry from a UserCharacter row."""
    sheet = dict(getattr(character, "sheet", None) or {})
    name = str(sheet.get("name") or "Character").strip() or "Character"
    profile_image = sheet.get("profile_image")
    return {
        "key": key,
        "character_id": str(character.id),
        "name": name,
        "persona": character_persona_summary(sheet),
        "profile_image": str(profile_image) if profile_image else None,
        "voice": _member_voice(sheet),
        "deleted": False,
    }


def resolve_live_members(
    stored_members: list[dict[str, Any]],
    live_characters: dict[str, Any],
) -> list[dict[str, Any]]:
    """Refresh members from current library sheets; keep stored persona if deleted."""
    resolved: list[dict[str, Any]] = []
    for idx, raw in enumerate(stored_members):
        key = str(raw.get("key") or f"c{idx + 1}")
        char_id = str(raw.get("character_id") or "")
        live = live_characters.get(char_id)
        if live is not None:
            resolved.append(build_member_snapshot(live, key))
            continue
        resolved.append(
            {
                "key": key,
                "character_id": char_id,
                "name": str(raw.get("name") or "Character"),
                "persona": str(raw.get("persona") or ""),
                "profile_image": None,
                "voice": raw.get("voice"),
                "deleted": True,
            }
        )
    return resolved


def default_chat_title(members: list[dict[str, Any]]) -> str:
    """Build the initial chat title from the cast's names."""
    names = [str(m.get("name") or "").strip() for m in members if str(m.get("name") or "").strip()]
    if not names:
        return "Character chat"
    title = f"{names[0]} & {names[1]}" if len(names) == 2 else ", ".join(names)
    if len(title) <= MAX_TITLE_CHARS:
        return title
    return title[: MAX_TITLE_CHARS - 1].rstrip() + "…"
