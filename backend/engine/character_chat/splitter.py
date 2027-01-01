"""Incremental stream splitter for multi-character @c1: / @c2: replies."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_MARKER_RE = re.compile(r"@(c[1-5])\s*:", re.IGNORECASE)
_PARTIAL_PREFIX_RE = re.compile(r"@(?:c(?:[1-5](?:\s*:?)?)?)?$", re.IGNORECASE)


@dataclass
class SplitEvent:
    """An incremental event emitted by :class:`ReplyStreamSplitter`."""

    kind: str  # "start" | "delta" | "end"
    turn_index: int
    member: dict[str, Any]
    text: str = ""


@dataclass
class ParsedReply:
    """A completed character reply produced after stream end."""

    member: dict[str, Any]
    text: str


class ReplyStreamSplitter:
    """Splits a single streamed LLM response into per-character replies at ``@cN:`` markers.

    Text before any marker (or when no marker appears at all) belongs to the first character.
    """

    def __init__(self, members: list[dict[str, Any]]) -> None:
        if not members:
            raise ValueError("ReplyStreamSplitter requires at least one member.")
        self._members = members
        self._by_key: dict[str, dict[str, Any]] = {str(m["key"]).lower(): m for m in members}
        self._buffer = ""
        self._current_member: dict[str, Any] | None = None
        self._current_text: list[str] = []
        self._turn_index = -1
        self._started = False
        self._completed: list[ParsedReply] = []

    def feed(self, chunk: str) -> list[SplitEvent]:
        """Consume a text chunk and return any complete ``SplitEvent`` items."""
        if not chunk:
            return []
        self._buffer += chunk
        return self._drain(final=False)

    def finish(self) -> tuple[list[SplitEvent], list[ParsedReply]]:
        """Flush remaining buffered text and close the active reply."""
        events = self._drain(final=True)
        if self._started and self._current_member is not None:
            full_text = "".join(self._current_text).strip()
            if full_text:
                self._completed.append(ParsedReply(member=self._current_member, text=full_text))
            events.append(
                SplitEvent(
                    kind="end",
                    turn_index=self._turn_index,
                    member=self._current_member,
                    text=full_text,
                )
            )
            self._started = False
        return events, list(self._completed)

    def _resolve_member(self, key: str) -> dict[str, Any]:
        return self._by_key.get(key.lower(), self._members[0])

    def _emit_text(self, text: str, events: list[SplitEvent]) -> None:
        if not text:
            return
        if not self._started:
            target = self._current_member or self._members[0]
            self._start_turn(target, events)
            text = text.lstrip()
            if not text:
                return
        self._current_text.append(text)
        events.append(
            SplitEvent(
                kind="delta",
                turn_index=self._turn_index,
                member=self._current_member or self._members[0],
                text=text,
            )
        )

    def _start_turn(self, member: dict[str, Any], events: list[SplitEvent]) -> None:
        if self._started and self._current_member is not None:
            full_text = "".join(self._current_text).strip()
            if full_text:
                self._completed.append(ParsedReply(member=self._current_member, text=full_text))
            events.append(
                SplitEvent(
                    kind="end",
                    turn_index=self._turn_index,
                    member=self._current_member,
                    text=full_text,
                )
            )
        self._turn_index += 1
        self._current_member = member
        self._current_text = []
        self._started = True
        events.append(
            SplitEvent(
                kind="start",
                turn_index=self._turn_index,
                member=member,
            )
        )

    def _drain(self, *, final: bool) -> list[SplitEvent]:
        events: list[SplitEvent] = []
        while self._buffer:
            match = _MARKER_RE.search(self._buffer)
            if match is not None:
                before = self._buffer[: match.start()]
                self._emit_text(before, events)
                next_member = self._resolve_member(match.group(1))
                self._start_turn(next_member, events)
                self._buffer = self._buffer[match.end() :].lstrip(" \t")
                continue

            if not final:
                partial = _PARTIAL_PREFIX_RE.search(self._buffer)
                if partial is not None:
                    safe = self._buffer[: partial.start()]
                    self._emit_text(safe, events)
                    self._buffer = self._buffer[partial.start() :]
                    break

            self._emit_text(self._buffer, events)
            self._buffer = ""
        return events
