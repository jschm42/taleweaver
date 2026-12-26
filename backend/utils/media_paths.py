"""Which files below ``DATA_DIR`` may be copied or bundled because a media URL names them.

Media URLs come from imported archives, scripts and the editor, and ``DATA_DIR`` also holds the
database, keys and logs. Copying or exporting whatever a URL names would hand those files out,
so both check the file extension here first.
"""

from __future__ import annotations

import os

IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg"})
AUDIO_EXTENSIONS = frozenset(
    {".mp3", ".wav", ".ogg", ".oga", ".opus", ".flac", ".m4a", ".aac", ".webm"}
)


def _extension(path: str) -> str:
    return os.path.splitext(path)[1].lower()


def is_image_path(path: str) -> bool:
    return _extension(path) in IMAGE_EXTENSIONS


def is_media_path(path: str) -> bool:
    return _extension(path) in IMAGE_EXTENSIONS | AUDIO_EXTENSIONS


def is_image_url(url: str) -> bool:
    """False for a ``/data/`` URL that names something else than an image."""
    if not url.startswith("/data/"):
        return True
    return is_image_path(url.split("?", 1)[0].split("#", 1)[0])
