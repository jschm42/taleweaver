"""Version numbers of releases: comparing them and finding the next one."""

from __future__ import annotations

import re
from typing import Optional

MAX_VERSION_LENGTH = 32
_LAST_NUMBER = re.compile(r"\d+$", re.ASCII)


def _release_key(release: Optional[str]) -> Optional[tuple[int, ...]]:
    parts = (release or "").split(".")
    if not all(part.isascii() and part.isdigit() and len(part) <= 9 for part in parts):
        return None
    numbers = [int(part) for part in parts]
    while numbers and numbers[-1] == 0:
        numbers.pop()
    return tuple(numbers)


def is_older(incoming: str, current: Optional[str]) -> bool:
    new, old = _release_key(incoming), _release_key(current)
    return new is not None and old is not None and new < old


def is_raised(version: str, released: Optional[str]) -> bool:
    """Whether ``version`` may follow ``released``; words can only be told apart."""
    if _release_key(version) is None or _release_key(released) is None:
        return version != released
    return is_older(released or "", version)


def next_version(released: str) -> str:
    """``1.0`` -> ``1.1``, ``beta`` -> ``beta.1``."""
    number = _LAST_NUMBER.search(released)
    if number is None:
        return f"{released[: MAX_VERSION_LENGTH - 2]}.1"
    raised = str(int(number.group()) + 1)
    return (released[: number.start()][: MAX_VERSION_LENGTH - len(raised)] + raised)[
        :MAX_VERSION_LENGTH
    ]
