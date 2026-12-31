"""Single-use tokens for prepared speech streams, shared by all server workers.

The request that prepares a stream and the ``<audio>`` element that plays it are two HTTP requests,
and with several gunicorn workers they often reach different processes. The prepared request is
therefore kept as a small encrypted file (it holds the API key) under ``DATA_DIR/tts_streams``. The
file name is a hash of the token, so the folder never shows a usable token.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import time
from dataclasses import asdict, dataclass
from typing import Any, Final, Optional

from backend.core.security import encryption_util
from backend.utils.path_security import safe_data_path

logger = logging.getLogger(__name__)

STREAM_DIR: Final = "tts_streams"
TOKEN_TTL_SECONDS: Final = 120


@dataclass(frozen=True)
class PendingStream:
    text: str
    voice_id: str
    model_id: str
    api_key: str
    voice_settings: Optional[dict[str, Any]] = None


def _token_path(token: str) -> str:
    return safe_data_path(STREAM_DIR, hashlib.sha256(token.encode()).hexdigest())


def _drop_expired(folder: str) -> None:
    oldest = time.time() - TOKEN_TTL_SECONDS
    with os.scandir(folder) as entries:
        for entry in entries:
            try:
                if entry.stat().st_mtime < oldest:
                    os.unlink(entry.path)
            except FileNotFoundError:
                continue  # Another worker used or removed it meanwhile.


def store_pending_stream(pending: PendingStream) -> str:
    """Keeps the prepared request and returns the token that plays it once."""
    folder = safe_data_path(STREAM_DIR)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    _drop_expired(folder)
    token = secrets.token_urlsafe(24)
    payload = {**asdict(pending), "expires_at": time.time() + TOKEN_TTL_SECONDS}
    descriptor = os.open(_token_path(token), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write(encryption_util.encrypt_key(json.dumps(payload)))
    return token


def take_pending_stream(token: str) -> Optional[PendingStream]:
    """The prepared request for ``token``, once; ``None`` when unknown, used or expired."""
    path = _token_path(token)
    try:
        with open(path, encoding="utf-8") as file:
            encrypted = file.read()
        # Only the worker that removes the file may play it.
        os.unlink(path)
    except FileNotFoundError:
        return None
    try:
        payload = json.loads(encryption_util.decrypt_key(encrypted))
    except ValueError:
        logger.warning("[TTS] A prepared speech stream could not be read.")
        return None
    if payload.pop("expires_at") <= time.time():
        return None
    return PendingStream(**payload)
