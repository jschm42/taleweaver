"""Async filters applied to LiteLLM streaming chunks (reasoning blocks, voice tags)."""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator, Callable
from typing import Any

logger = logging.getLogger(__name__)

# Reasoning blocks are model-family specific:
#   DeepSeek / Qwen / GLM / gpt-oss / ... : _THINK_OPEN ... _THINK_CLOSE
#   Gemma 4                               : <|channel>thought ... <channel|>
# `<|channel>` is always followed by the literal word `thought` when Gemma 4 thinks, and an
# engine may drop those control tokens, so the opener is matched without the word.
#
# The two markers of the first pair are assembled from fragments on purpose: written as one
# literal, a closing-tag-like sequence is stripped by HTML-sanitizing tooling and pipelines.
_ANGLE = "<"
_THINK_OPEN = _ANGLE + "think" + ">"
_THINK_CLOSE = _ANGLE + "/think" + ">"
_CHANNEL_OPEN = "<|channel>"
_CHANNEL_CLOSE = "<channel|>"
_REASONING_OPENERS: tuple[tuple[str, str], ...] = (
    (_THINK_OPEN, _THINK_CLOSE),
    (_CHANNEL_OPEN, _CHANNEL_CLOSE),
)
_REASONING_MARKERS: tuple[str, ...] = (
    _THINK_OPEN,
    _THINK_CLOSE,
    _CHANNEL_OPEN,
    _CHANNEL_CLOSE,
)
# Gemma 4's chat template primes `<|channel>thought\n<channel|>` on the model turn (it
# suppresses "ghost" thought channels), so a client that never sees the opener still gets the
# tail: `thought\n<channel|>answer`. A closing marker without an opener therefore ends leaked
# reasoning rather than the answer.
_ORPHAN_HEAD_RE = re.compile(r"\s*thought\s*", re.IGNORECASE)
# The primed tail with reasoning behind it, i.e. a channel whose opener the engine swallowed:
# `thought\n<reasoning><channel|>answer`. The line break is what tells the two apart - the
# template always writes it, and it keeps the rule away from a sentence that happens to begin
# with the word `thought`.
_LEAKED_HEAD_RE = re.compile(r"\s*thought\s*\n", re.IGNORECASE)
_REASONING_BLOCK_RE = re.compile(
    "|".join(
        f"{re.escape(opener)}[\\s\\S]*?(?:{re.escape(closer)}|$)"
        for opener, closer in _REASONING_OPENERS
    ),
    re.IGNORECASE,
)
_REASONING_TEXT_RE = re.compile(
    "|".join(
        f"{re.escape(opener)}([\\s\\S]*?)(?:{re.escape(closer)}|$)"
        for opener, closer in _REASONING_OPENERS
    ),
    re.IGNORECASE,
)
_CHANNEL_WORD_RE = re.compile(r"^\s*thought\s*\n?", re.IGNORECASE)

# Flush the buffered stream start once enough text arrived to normalize a leading voice tag.
_VOICE_PREFIX_MAX_CHARS = 60
_VOICE_PREFIX_TAG_MIN_CHARS = 15
_VOICE_PREFIX_PLAIN_MIN_CHARS = 30


def chunk_delta(chunk: Any) -> str | None:
    """Returns the text delta of a streaming chunk, or None when it carries no text."""
    try:
        delta = chunk.choices[0].delta.content
    except (AttributeError, IndexError, TypeError):
        return None
    return delta if isinstance(delta, str) and delta else None


def set_chunk_delta(chunk: Any, content: str) -> None:
    """Replaces the text delta of a chunk (immutable pydantic deltas are copied)."""
    try:
        chunk.choices[0].delta.content = content
        return
    except Exception:  # frozen delta objects raise various errors
        logger.debug("Delta is immutable; replacing it with a copy.")
    try:
        delta_obj = chunk.choices[0].delta
        copy_fn = getattr(delta_obj, "model_copy", None) or delta_obj.copy
        chunk.choices[0].delta = copy_fn(update={"content": content})
    except Exception as e:  # never break the narration stream
        logger.warning("Failed to modify streaming chunk content: %s", e)


def _partial_tag_suffix_len(buffer: str, tag: str) -> int:
    """Length of the shortest proper prefix of `tag` that `buffer` ends with (0 if none)."""
    return next((i for i in range(1, len(tag)) if buffer.endswith(tag[:i])), 0)


def _partial_marker_len(buffer: str) -> int:
    """Longest trailing partial marker, i.e. how much of the buffer must wait for more input."""
    return max(_partial_tag_suffix_len(buffer, marker) for marker in _REASONING_MARKERS)


def _next_marker(buffer: str) -> tuple[int, str, str] | None:
    """First reasoning marker as (index, marker, close_tag), or None.

    A bare closing marker is a marker too: it ends a thought channel whose opener the engine
    swallowed. On a tie the longer marker wins.
    """
    hits: list[tuple[int, str, str]] = []
    for opener, closer in _REASONING_OPENERS:
        index = buffer.find(opener)
        if index != -1:
            hits.append((index, opener, closer))
    index = buffer.find(_CHANNEL_CLOSE)
    if index != -1:
        hits.append((index, _CHANNEL_CLOSE, ""))
    if not hits:
        return None
    return min(hits, key=lambda hit: (hit[0], -len(hit[1])))


def _orphan_head_len(buffer: str) -> int:
    """Length of a leading `thought` still waiting for its closing marker (0 if it is not one)."""
    if _CHANNEL_CLOSE in buffer or _next_marker(buffer) is not None:
        return 0
    return len(buffer) if _ORPHAN_HEAD_RE.fullmatch(buffer) else 0


def _is_leaked_head(head: str) -> bool:
    """Whether the text in front of an opener-less closer is leaked reasoning.

    That is the primed empty channel (`thought\n<channel|>` in front of the answer) and the tail
    of a channel whose opener the engine swallowed (`thought\n<reasoning><channel|>`). The word
    `thought` inside an answer is not reasoning, and neither is any other text, so a stray closing
    marker never swallows the answer it follows.
    """
    return bool(_ORPHAN_HEAD_RE.fullmatch(head) or _LEAKED_HEAD_RE.match(head))


def _strip_orphan_closers(text: str) -> str:
    """Removes every `<channel|>` whose opener never reached the client.

    Only the marker itself goes: the text in front of a stray closer is the answer and stays.
    The exception is the leaked reasoning described in `_is_leaked_head`, which the marker ends.
    """
    kept: list[str] = []
    rest = text
    while _CHANNEL_CLOSE in rest:
        head, _, rest = rest.partition(_CHANNEL_CLOSE)
        if not _is_leaked_head(head):
            kept.append(head)
    kept.append(rest)
    return "".join(kept)


def strip_thinking_blocks(text: str) -> str:
    """Removes every reasoning block from a complete (already received) text."""
    if not text:
        return ""
    return _strip_orphan_closers(_REASONING_BLOCK_RE.sub("", text)).strip()


def extract_thinking_blocks(text: str) -> str:
    """Returns the reasoning text of every block in `text`, joined by newlines."""
    if not text:
        return ""
    found = [
        _CHANNEL_WORD_RE.sub("", match.group(1) or match.group(2) or "").strip()
        for match in _REASONING_TEXT_RE.finditer(text)
    ]
    return "\n".join(part for part in found if part)


class ThinkTagStripper:
    """Incrementally removes reasoning blocks from streamed text.

    Understands the think open/close pair and Gemma 4's `<|channel>thought...<channel|>`,
    including a thought channel whose opener never reached the client and a dangling, never
    closed block (a truncated answer).
    """

    def __init__(self) -> None:
        self.close_tag: str | None = None
        self.buffer = ""
        self.emitted_visible = False

    def feed(self, delta: str) -> str:
        self.buffer += delta
        cleaned = ""
        while self.buffer:
            if self.close_tag is not None:
                if not self._drop_until_close():
                    break
                continue
            visible, waiting = self._consume_visible()
            cleaned += visible
            if waiting:
                break
        self.emitted_visible = self.emitted_visible or bool(cleaned.strip())
        return cleaned

    def _drop_until_close(self) -> bool:
        """Drops reasoning text; returns whether the closing marker was found."""
        close_tag = self.close_tag or ""
        index = self.buffer.find(close_tag)
        if index != -1:
            self.buffer = self.buffer[index + len(close_tag) :]
            self.close_tag = None
            return True
        hold = _partial_tag_suffix_len(self.buffer, close_tag)
        # Hold a partial closing tag until the next chunk arrives.
        self.buffer = self.buffer[-hold:] if hold else ""
        return False

    def flush(self) -> str:
        """Text still held back when the stream ends, i.e. what no further chunk can resolve.

        A held suffix is only ever a partial marker or the primed `thought` of a channel, and
        neither can still become a marker once the stream is over. Text held *inside* an open
        channel is reasoning, so it stays hidden.
        """
        remaining, self.buffer = self.buffer, ""
        return "" if self.close_tag is not None else remaining

    def _consume_visible(self) -> tuple[str, bool]:
        """Returns (visible text, whether more input is needed before deciding)."""
        marker = _next_marker(self.buffer)
        if marker is not None:
            index, found, close_tag = marker
            head = self.buffer[:index]
            # A closer with no opener only ends leaked reasoning; anywhere else it is stray, and
            # the text in front of it is the answer.
            visible = "" if found == _CHANNEL_CLOSE and _is_leaked_head(head) else head
            self.buffer = self.buffer[index + len(found) :]
            self.close_tag = close_tag or None
            return visible, False
        hold = _partial_marker_len(self.buffer)
        if not self.emitted_visible:
            # `thought` is ambiguous only while it is the first thing in the answer: there it may
            # still be the primed channel the engine dropped the opener of. Later on it is a word.
            hold = max(hold, _orphan_head_len(self.buffer))
        keep_from = len(self.buffer) - hold
        visible, self.buffer = self.buffer[:keep_from], self.buffer[keep_from:]
        return visible, True


async def clean_stream_thinking(stream: AsyncIterator[Any]) -> AsyncIterator[Any]:
    """Strips reasoning blocks from stream chunks on-the-fly.

    One chunk is held back so that a marker split across chunks is never cut off, and so that the
    text the stripper still holds when the stream ends can be appended to that last chunk instead
    of being lost.
    """
    stripper = ThinkTagStripper()
    pending = None
    async for chunk in stream:
        delta = chunk_delta(chunk)
        if delta is not None:
            set_chunk_delta(chunk, stripper.feed(delta))
        if pending is not None:
            yield pending
        pending = chunk

    if pending is not None:
        tail = stripper.flush()
        if tail:
            set_chunk_delta(pending, (chunk_delta(pending) or "") + tail)
        yield pending


def _voice_prefix_ready(buffer: str) -> bool:
    has_newline_with_content = "\n" in buffer and bool(buffer.split("\n", 1)[1].strip())
    return (
        len(buffer) >= _VOICE_PREFIX_MAX_CHARS
        or has_newline_with_content
        or ("]" in buffer and len(buffer) >= _VOICE_PREFIX_TAG_MIN_CHARS)
        or (len(buffer) >= _VOICE_PREFIX_PLAIN_MIN_CHARS and "[" not in buffer)
    )


def _normalize_prefix(prefix: str, normalize: Callable[[str], str]) -> str:
    """Normalizes a stream prefix, keeping its trailing whitespace.

    The prefix usually ends between two words. `normalize` trims tagged lines, which would glue
    the last buffered word to the next chunk ("The " + "door" -> "Thedoor").
    """
    trailing = prefix[len(prefix.rstrip()) :]
    return normalize(prefix).rstrip() + trailing


async def clean_stream_voice_tags(
    stream: AsyncIterator[Any], normalize: Callable[[str], str]
) -> AsyncIterator[Any]:
    """Buffers the start of the stream and normalizes a leading voice tag once."""
    buffer = ""
    prefix_processed = False
    last_chunk = None

    async for chunk in stream:
        delta = chunk_delta(chunk)
        if delta is None or prefix_processed:
            yield chunk
            continue

        buffer += delta
        last_chunk = chunk
        if _voice_prefix_ready(buffer):
            set_chunk_delta(chunk, _normalize_prefix(buffer, normalize))
            prefix_processed = True
            yield chunk

    if not prefix_processed and last_chunk is not None:
        set_chunk_delta(last_chunk, _normalize_prefix(buffer, normalize))
        yield last_chunk
