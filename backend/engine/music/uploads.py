"""Audio files players upload to "My music": checks, storage and signed playback links.

Files live in ``DATA_DIR/music_uploads/<user id>/<random>.<ext>``. The ``/data`` mount refuses
that folder (``main.SafeStaticFiles``), because a player's music is theirs alone; the
``<audio>`` element cannot send the Bearer token, so the API hands out short-lived links signed
with the server's ``SECRET_KEY`` (``signed_file_url``) and ``GET /api/music/files/{track_id}``
checks them.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time
import uuid
from typing import Optional

from backend.core.config import settings
from backend.engine.music.catalog import MusicInputError
from backend.utils.path_security import (
    assert_within_data_dir,
    safe_data_path,
    sanitize_relative_segment,
)

UPLOAD_DIR_NAME = "music_uploads"
LINK_LIFETIME_SECONDS = 12 * 3600
_MB = 1024 * 1024

# Extension -> (media type, check of the first bytes).
_AUDIO_TYPES: dict[str, str] = {
    "mp3": "audio/mpeg",
    "ogg": "audio/ogg",
    "opus": "audio/ogg",
    "oga": "audio/ogg",
    "wav": "audio/wav",
    "flac": "audio/flac",
    "m4a": "audio/mp4",
    "aac": "audio/aac",
    "webm": "audio/webm",
}


def uploads_enabled() -> bool:
    return bool(settings.MUSIC_UPLOADS_ENABLED)


def max_file_bytes() -> int:
    return max(1, int(settings.MUSIC_UPLOAD_MAX_FILE_MB)) * _MB


def quota_bytes() -> int:
    return max(1, int(settings.MUSIC_UPLOAD_QUOTA_MB)) * _MB


def upload_limits() -> dict[str, object]:
    """What the client shows next to the upload button."""
    return {
        "enabled": uploads_enabled(),
        "max_file_mb": int(settings.MUSIC_UPLOAD_MAX_FILE_MB),
        "quota_mb": int(settings.MUSIC_UPLOAD_QUOTA_MB),
        "extensions": sorted(_AUDIO_TYPES),
    }


def _sniff_extension(head: bytes) -> Optional[str]:
    """The audio format the first bytes show, or None for anything else."""
    checks: tuple[tuple[bool, str], ...] = (
        (
            head[:3] == b"ID3" or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0),
            "mp3",
        ),
        (head[:4] == b"OggS", "ogg"),
        (head[:4] == b"RIFF" and head[8:12] == b"WAVE", "wav"),
        (head[:4] == b"fLaC", "flac"),
        (head[4:8] == b"ftyp", "m4a"),
        (head[:4] == b"\x1aE\xdf\xa3", "webm"),
    )
    return next((ext for matched, ext in checks if matched), None)


def check_audio_upload(original_name: str, data: bytes) -> str:
    """The extension to store ``data`` under; raises ``MusicInputError`` for non-audio."""
    if not data:
        raise MusicInputError("The file is empty.")
    if len(data) > max_file_bytes():
        raise MusicInputError(f"A file may be at most {settings.MUSIC_UPLOAD_MAX_FILE_MB} MB.")
    claimed = os.path.splitext(os.path.basename(original_name or ""))[1].lstrip(".").lower()
    if claimed not in _AUDIO_TYPES:
        raise MusicInputError("Upload an audio file: " + ", ".join(sorted(_AUDIO_TYPES)) + ".")
    sniffed = _sniff_extension(data[:16])
    if sniffed is None:
        raise MusicInputError("This file does not look like audio.")
    # .opus/.oga are Ogg, .aac may be ADTS (looks like MP3 frames): keep the player's name.
    return claimed


def _user_dir(user_id: str) -> str:
    return safe_data_path(UPLOAD_DIR_NAME, user_id)


def file_path(user_id: str, file_name: str) -> str:
    """The validated path of a stored upload (raises ``ValueError`` for a bad name)."""
    safe_name = sanitize_relative_segment(file_name)
    if not safe_name:
        raise ValueError("Invalid file name.")
    return assert_within_data_dir(os.path.join(_user_dir(user_id), safe_name))


def store_upload(user_id: str, extension: str, data: bytes) -> str:
    """Write ``data`` under a random name and return that name."""
    file_name = f"{uuid.uuid4().hex}.{extension}"
    target = file_path(user_id, file_name)
    os.makedirs(_user_dir(user_id), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(data)
    return file_name


def remove_upload(user_id: str, file_name: Optional[str]) -> None:
    if not file_name:
        return
    try:
        os.remove(file_path(user_id, file_name))
    except (FileNotFoundError, ValueError):
        return


def media_type(file_name: str) -> str:
    return _AUDIO_TYPES.get(file_name.rsplit(".", 1)[-1].lower(), "application/octet-stream")


def _signature(track_id: str, expires: int) -> str:
    key = str(settings.SECRET_KEY or "").encode()
    return hmac.new(key, f"music:{track_id}:{expires}".encode(), hashlib.sha256).hexdigest()


def signed_file_url(track_id: str, now: Optional[float] = None) -> str:
    """A playback link for the uploaded track, valid for ``LINK_LIFETIME_SECONDS``.

    The expiry is rounded to the hour, so the link stays the same for a while and the
    browser can cache the file.
    """
    current = int(now if now is not None else time.time())
    expires = (current // 3600 + 1) * 3600 + LINK_LIFETIME_SECONDS
    return f"/api/music/files/{track_id}?exp={expires}&sig={_signature(track_id, expires)}"


def link_is_valid(track_id: str, expires: int, signature: str) -> bool:
    if expires < int(time.time()):
        return False
    return hmac.compare_digest(_signature(track_id, expires), signature or "")
