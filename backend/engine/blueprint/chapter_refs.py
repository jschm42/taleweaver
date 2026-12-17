"""Chapter references of quests and awards (``chapter: 2`` -> ``sequence_id``).

Blueprint chapters are numbered (``SEQ_<n>``), but the World-Builder may name the generated
chapter differently (``SEQ_1_ESCAPE``). After the merge, a ``SEQ_<n>`` reference that names no
chapter is pointed at the chapter with ``order`` n.
"""

from __future__ import annotations

import re
from typing import Any

_NUMBERED = re.compile(r"SEQ_(\d+)")


def resolve_chapter_refs(manifest: dict[str, Any]) -> None:
    """Rewrites numbered ``sequence_id`` references of quests and awards in place."""
    sequences = [s for s in manifest.get("sequences") or [] if isinstance(s, dict)]
    ids = {str(s.get("id") or "") for s in sequences}
    by_order = {str(s.get("order")): str(s.get("id") or "") for s in sequences if s.get("id")}
    for collection in ("quests", "awards"):
        for entry in manifest.get(collection) or []:
            if not isinstance(entry, dict):
                continue
            ref = str(entry.get("sequence_id") or "")
            match = _NUMBERED.fullmatch(ref)
            if ref in ids or not match or match.group(1) not in by_order:
                continue
            entry["sequence_id"] = by_order[match.group(1)]
