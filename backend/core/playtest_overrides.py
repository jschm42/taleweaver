"""Temporary playtest setting overrides persisted atomically in ``DATA_DIR``.

Allows an external test agent (via MCP) to temporarily suppress automatic TTS / Auto-Speak
across server configuration, user defaults, and optionally an active game session, then
restore every changed setting to its exact pre-override value when done or on TTL expiry.

Overridden targets (for ``auto_speak`` / ``auto_tts``):
1. ``ServerSettings.tts_settings``: ``enabled`` and ``auto_speak`` flags.
2. ``User.game_settings["tts_preferences"]``: ``enabled`` and per-voice channel flags
   (``gm``, ``protagonist``, ``npcs``, ``system``, ``readables``), used by user profile
   responses and copied into new sessions by ``session_starter``.
3. ``SessionState.entity_states["__tts_auto_speak__"]`` (when ``session_id`` is provided):
   active session Auto-Speak flags.
"""

from __future__ import annotations

import copy
import json
import math
import os
import tempfile
from collections.abc import Mapping
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from backend.core.config import PROJECT_ROOT, settings
from backend.core.global_settings import get_server_settings_for_update
from backend.core.mcp_settings import normalize_utc
from backend.core.tts_preferences import (
    DEFAULT_TTS_PREFERENCES,
    TTS_AUTO_SPEAK_KEY,
    TTS_PREFERENCES_KEY,
)
from backend.models.base import utc_now
from backend.models.game_session import GameSession
from backend.models.server_settings import SERVER_SETTINGS_ID, ServerSettings
from backend.models.session_state import SessionState
from backend.models.user import User

PLAYTEST_OVERRIDE_FILENAME = "playtest_overrides.json"
DEFAULT_TTL_SECONDS = 3600
MAX_TTL_SECONDS = 86400
ALLOWED_OVERRIDE_KEYS: frozenset[str] = frozenset({"auto_speak", "auto_tts"})
DEFAULT_OVERRIDES: dict[str, bool] = {"auto_speak": False}

_SUPPRESSED_TTS_PREFERENCES: dict[str, bool] = {
    "enabled": False,
    "gm": False,
    "protagonist": False,
    "npcs": False,
    "system": False,
    "readables": False,
}


def playtest_override_path() -> Path:
    """Return the path of the JSON override record inside ``DATA_DIR``."""
    data_dir = Path(settings.DATA_DIR)
    if not data_dir.is_absolute():
        data_dir = PROJECT_ROOT / data_dir
    return data_dir.resolve() / PLAYTEST_OVERRIDE_FILENAME


def _mark_json_modified(obj: Any, field: str) -> None:
    if hasattr(obj, "_sa_instance_state"):
        flag_modified(obj, field)


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            dir=path.parent,
            prefix=".playtest_overrides.",
            suffix=".tmp",
            delete=False,
            encoding="utf-8",
        ) as handle:
            tmp_path = handle.name
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def _load_raw_record(path: Path) -> Optional[dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Corrupted playtest override file '{path.name}': {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Invalid playtest override file '{path.name}': expected JSON object.")
    return data


def _parse_iso_utc(raw: Any) -> Optional[datetime]:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        parsed = datetime.fromisoformat(raw.strip())
    except ValueError:
        return None
    return normalize_utc(parsed)


def _current_utc(now: Optional[datetime]) -> datetime:
    resolved = normalize_utc(now)
    return resolved if resolved is not None else utc_now()


def is_record_expired(record: Mapping[str, Any], now: Optional[datetime] = None) -> bool:
    """Return True when the override record has passed its TTL."""
    expires_at = _parse_iso_utc(record.get("expires_at"))
    if expires_at is None:
        return True
    return _current_utc(now) >= expires_at


def _remaining_ttl_seconds(record: Mapping[str, Any], now: datetime) -> int:
    expires_at = _parse_iso_utc(record.get("expires_at"))
    if expires_at is None or now >= expires_at:
        return 0
    return max(0, math.ceil((expires_at - now).total_seconds()))


def read_active_override_record(now: Optional[datetime] = None) -> Optional[dict[str, Any]]:
    """Read the persisted override record, returning ``None`` when absent or expired."""
    record = _load_raw_record(playtest_override_path())
    if record is None or is_record_expired(record, now):
        return None
    return record


def validate_overrides(raw: Optional[Mapping[str, Any]]) -> dict[str, bool]:
    """Validate and normalize override keys against ``ALLOWED_OVERRIDE_KEYS``."""
    if raw is None:
        return dict(DEFAULT_OVERRIDES)
    if not raw:
        raise ValueError("overrides must contain at least one allowed key.")

    unknown = sorted(set(raw) - ALLOWED_OVERRIDE_KEYS)
    if unknown:
        allowed = ", ".join(sorted(ALLOWED_OVERRIDE_KEYS))
        raise ValueError(
            f"Unsupported override key(s): {', '.join(unknown)}. Allowed keys: {allowed}."
        )

    for key, value in raw.items():
        if not isinstance(value, bool):
            raise ValueError(f"Override '{key}' must be a boolean.")

    if "auto_speak" in raw and "auto_tts" in raw and raw["auto_speak"] != raw["auto_tts"]:
        raise ValueError("Conflicting values for 'auto_speak' and 'auto_tts'.")

    auto_speak = raw["auto_speak"] if "auto_speak" in raw else raw["auto_tts"]
    return {"auto_speak": auto_speak}


def validate_ttl_seconds(ttl_seconds: Optional[int]) -> int:
    """Validate optional TTL seconds (default 3600)."""
    if ttl_seconds is None:
        return DEFAULT_TTL_SECONDS
    if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int):
        raise ValueError("ttl_seconds must be an integer.")
    if ttl_seconds < 1 or ttl_seconds > MAX_TTL_SECONDS:
        raise ValueError(f"ttl_seconds must be between 1 and {MAX_TTL_SECONDS}.")
    return ttl_seconds


def _override_preferences_payload(auto_speak: bool) -> dict[str, bool]:
    if auto_speak:
        return dict(DEFAULT_TTS_PREFERENCES)
    return dict(_SUPPRESSED_TTS_PREFERENCES)


async def _resolve_session_and_state(
    db: AsyncSession, session_id: str, owner_id: Optional[str]
) -> tuple[GameSession, SessionState, Optional[User]]:
    sid = session_id.strip()
    if not sid:
        raise ValueError("session_id must not be empty.")

    stmt = (
        select(GameSession, SessionState, User)
        .outerjoin(SessionState, SessionState.session_id == GameSession.id)
        .outerjoin(User, User.id == GameSession.user_id)
    )
    if owner_id is not None:
        stmt = stmt.where(GameSession.user_id == owner_id)

    row = (await db.execute(stmt.where(GameSession.id == sid))).first()
    if row is None:
        matches = (await db.execute(stmt.where(GameSession.id.startswith(sid)).limit(10))).all()
        if not matches:
            raise LookupError(f"Session '{sid}' not found.")
        if len(matches) > 1:
            ids = ", ".join(item[0].id for item in matches)
            raise ValueError(f"Session prefix '{sid}' is ambiguous: {ids}")
        row = matches[0]

    game, state, session_user = row
    if state is None:
        raise LookupError(f"Session '{game.id}' has no state.")
    return game, state, session_user


def _snapshot_server_tts(tts_settings: Optional[dict[str, Any]]) -> dict[str, Any]:
    if tts_settings is None:
        return {
            "was_none": True,
            "had_enabled": False,
            "enabled": None,
            "had_auto_speak": False,
            "auto_speak": None,
        }
    return {
        "was_none": False,
        "had_enabled": "enabled" in tts_settings,
        "enabled": copy.deepcopy(tts_settings.get("enabled")),
        "had_auto_speak": "auto_speak" in tts_settings,
        "auto_speak": copy.deepcopy(tts_settings.get("auto_speak")),
    }


def _snapshot_dict_key(mapping: Optional[dict[str, Any]], key: str) -> dict[str, Any]:
    if mapping is None:
        return {"was_none": True, "had_key": False, "value": None}
    return {
        "was_none": False,
        "had_key": key in mapping,
        "value": copy.deepcopy(mapping.get(key)),
    }


def _apply_server_override(server: ServerSettings, auto_speak: bool) -> None:
    updated = copy.deepcopy(server.tts_settings) if isinstance(server.tts_settings, dict) else {}
    updated["enabled"] = auto_speak
    updated["auto_speak"] = auto_speak
    server.tts_settings = updated
    _mark_json_modified(server, "tts_settings")


def _apply_user_override(user: User, auto_speak: bool) -> None:
    updated = dict(user.game_settings or {})
    updated[TTS_PREFERENCES_KEY] = _override_preferences_payload(auto_speak)
    user.game_settings = updated
    _mark_json_modified(user, "game_settings")


def _apply_session_override(state: SessionState, auto_speak: bool) -> None:
    updated = dict(state.entity_states or {})
    updated[TTS_AUTO_SPEAK_KEY] = _override_preferences_payload(auto_speak)
    state.entity_states = updated
    _mark_json_modified(state, "entity_states")


def _restore_server_tts(server: ServerSettings, snap: Mapping[str, Any]) -> None:
    if snap.get("was_none"):
        server.tts_settings = None
        _mark_json_modified(server, "tts_settings")
        return

    restored = copy.deepcopy(server.tts_settings) if isinstance(server.tts_settings, dict) else {}
    for key, had_key in (("enabled", "had_enabled"), ("auto_speak", "had_auto_speak")):
        if snap.get(had_key):
            restored[key] = copy.deepcopy(snap.get(key))
        else:
            restored.pop(key, None)
    server.tts_settings = restored
    _mark_json_modified(server, "tts_settings")


def _restore_dict_key(
    current: Optional[dict[str, Any]], snap: Mapping[str, Any], key: str
) -> Optional[dict[str, Any]]:
    restored = dict(current or {})
    if snap.get("had_key"):
        restored[key] = copy.deepcopy(snap.get("value"))
    else:
        restored.pop(key, None)
    if snap.get("was_none") and not restored:
        return None
    return restored


async def _find_user_for_restore(
    db: AsyncSession, user_id: str, acting_user: Optional[User]
) -> Optional[User]:
    fetched = await db.get(User, user_id)
    if fetched is not None:
        return fetched
    if acting_user is not None and getattr(acting_user, "id", None) == user_id:
        return acting_user
    return None


async def _restore_from_record(
    db: AsyncSession,
    record: Mapping[str, Any],
    *,
    acting_user: Optional[User] = None,
) -> dict[str, Any]:
    snapshots = record.get("snapshots") or {}
    restored_server = False
    restored_users: list[str] = []
    restored_sessions: list[str] = []

    server_tts_after: Optional[dict[str, Any]] = None
    server_snap = snapshots.get("server_tts_settings")
    if isinstance(server_snap, Mapping):
        server = await db.get(ServerSettings, SERVER_SETTINGS_ID)
        if server is not None:
            _restore_server_tts(server, server_snap)
            server_tts_after = copy.deepcopy(server.tts_settings)
            restored_server = True

    for user_id, user_snap in (snapshots.get("users") or {}).items():
        if not isinstance(user_snap, Mapping):
            continue
        target_user = await _find_user_for_restore(db, str(user_id), acting_user)
        if target_user is None:
            continue
        target_user.game_settings = _restore_dict_key(
            target_user.game_settings, user_snap, TTS_PREFERENCES_KEY
        )
        _mark_json_modified(target_user, "game_settings")
        restored_users.append(str(user_id))

    for sid, session_snap in (snapshots.get("sessions") or {}).items():
        if not isinstance(session_snap, Mapping):
            continue
        state = (
            await db.execute(select(SessionState).where(SessionState.session_id == str(sid)))
        ).scalar_one_or_none()
        if state is None:
            continue
        state.entity_states = _restore_dict_key(
            state.entity_states, session_snap, TTS_AUTO_SPEAK_KEY
        )
        _mark_json_modified(state, "entity_states")
        restored_sessions.append(str(sid))

    await db.commit()
    if acting_user is not None and restored_server:
        acting_user.tts_settings = server_tts_after

    playtest_override_path().unlink(missing_ok=True)
    return {
        "server_tts_settings": restored_server,
        "user_ids": sorted(restored_users),
        "session_ids": sorted(restored_sessions),
    }


def _collect_target_users(user: Optional[User], session_user: Optional[User]) -> list[User]:
    users: list[User] = []
    seen_ids: set[str] = set()
    for candidate in (user, session_user):
        if candidate is None:
            continue
        cid = str(getattr(candidate, "id", "") or "")
        if cid and cid in seen_ids:
            continue
        if cid:
            seen_ids.add(cid)
        users.append(candidate)
    return users


def _status_payload(record: Mapping[str, Any], current: datetime) -> dict[str, Any]:
    snapshots = record.get("snapshots") or {}
    user_ids = sorted((snapshots.get("users") or {}).keys())
    session_ids = sorted((snapshots.get("sessions") or {}).keys())
    return {
        "active": True,
        "expired": False,
        "auto_restored": False,
        "ttl_seconds": int(record.get("ttl_seconds") or DEFAULT_TTL_SECONDS),
        "remaining_ttl_seconds": _remaining_ttl_seconds(record, current),
        "created_at": record.get("created_at"),
        "updated_at": record.get("updated_at"),
        "expires_at": record.get("expires_at"),
        "overrides": dict(record.get("overrides") or {}),
        "session_ids": session_ids,
        "overridden_targets": {
            "server_tts_settings": ["enabled", "auto_speak"],
            "user_ids": user_ids,
            "session_ids": session_ids,
        },
    }


async def begin_playtest_override(
    db: AsyncSession,
    *,
    user: Optional[User] = None,
    overrides: Optional[Mapping[str, Any]] = None,
    ttl_seconds: Optional[int] = None,
    session_id: Optional[str] = None,
    owner_id: Optional[str] = None,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """Snapshot previous settings, apply overrides, and persist the record atomically."""
    normalized_overrides = validate_overrides(overrides)
    ttl = validate_ttl_seconds(ttl_seconds)
    current = _current_utc(now)

    resolved_session: Optional[tuple[GameSession, SessionState, Optional[User]]] = None
    if session_id is not None:
        resolved_session = await _resolve_session_and_state(db, session_id, owner_id)

    path = playtest_override_path()
    existing = _load_raw_record(path)
    if existing is not None and is_record_expired(existing, current):
        await _restore_from_record(db, existing, acting_user=user)
        existing = None

    server = await get_server_settings_for_update(db)
    snapshots = copy.deepcopy(existing.get("snapshots")) if existing else {}
    snapshots.setdefault("server_tts_settings", _snapshot_server_tts(server.tts_settings))
    user_snaps: dict[str, Any] = snapshots.setdefault("users", {})
    session_snaps: dict[str, Any] = snapshots.setdefault("sessions", {})

    session_user = resolved_session[2] if resolved_session else None
    target_users = _collect_target_users(user, session_user)
    for target_user in target_users:
        uid = str(target_user.id)
        if uid not in user_snaps:
            user_snaps[uid] = _snapshot_dict_key(target_user.game_settings, TTS_PREFERENCES_KEY)

    if resolved_session is not None:
        game, state, _ = resolved_session
        if game.id not in session_snaps:
            session_snaps[game.id] = _snapshot_dict_key(state.entity_states, TTS_AUTO_SPEAK_KEY)

    auto_speak = normalized_overrides["auto_speak"]
    _apply_server_override(server, auto_speak)
    for target_user in target_users:
        _apply_user_override(target_user, auto_speak)
    if resolved_session is not None:
        _apply_session_override(resolved_session[1], auto_speak)

    created_at = str(existing["created_at"]) if existing else current.isoformat()
    expires_at = (current + timedelta(seconds=ttl)).isoformat()
    record: dict[str, Any] = {
        "version": 1,
        "created_at": created_at,
        "updated_at": current.isoformat(),
        "expires_at": expires_at,
        "ttl_seconds": ttl,
        "overrides": normalized_overrides,
        "snapshots": snapshots,
    }
    await db.commit()
    _atomic_write_json(path, record)
    if user is not None:
        user.tts_settings = copy.deepcopy(server.tts_settings)

    return {"status": "active", **_status_payload(record, current)}


async def get_playtest_override_status(
    db: AsyncSession,
    *,
    acting_user: Optional[User] = None,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """Return active override status + remaining TTL; auto-restores when expired."""
    current = _current_utc(now)
    record = _load_raw_record(playtest_override_path())
    if record is None:
        return {
            "active": False,
            "expired": False,
            "auto_restored": False,
            "remaining_ttl_seconds": 0,
            "overrides": None,
            "session_ids": [],
        }

    if is_record_expired(record, current):
        await _restore_from_record(db, record, acting_user=acting_user)
        return {
            "active": False,
            "expired": True,
            "auto_restored": True,
            "remaining_ttl_seconds": 0,
            "overrides": None,
            "session_ids": [],
        }

    return _status_payload(record, current)


async def end_playtest_override(
    db: AsyncSession,
    *,
    acting_user: Optional[User] = None,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """Restore previous settings from the persisted snapshot (idempotent)."""
    current = _current_utc(now)
    record = _load_raw_record(playtest_override_path())
    if record is None:
        return {
            "status": "none_active",
            "restored": False,
            "was_active": False,
            "was_expired": False,
            "restored_targets": {
                "server_tts_settings": False,
                "user_ids": [],
                "session_ids": [],
            },
        }

    expired = is_record_expired(record, current)
    restored_targets = await _restore_from_record(db, record, acting_user=acting_user)
    return {
        "status": "restored",
        "restored": True,
        "was_active": not expired,
        "was_expired": expired,
        "restored_targets": restored_targets,
    }
