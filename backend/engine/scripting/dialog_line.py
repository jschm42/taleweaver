"""What the speaker of a choice dialog says, as a line of the story feed.

A dialog with a ``speaker`` reads like any other conversation: its prompt is shown (and read
aloud) as the speaker's own speech panel above the options and saved to the chat once the player
answered. A dialog without a speaker (a control panel, a dilemma) keeps its prompt in the panel.

Authors write both ``"Who sent you?"`` and ``Brom wipes the counter. "Long road?"``. Quoted
speech makes the text around it narration; without it, the whole prompt is spoken.
"""

from __future__ import annotations

import re
from typing import Any, Optional

_CODE_FENCE = re.compile(r"(```.*?```)", re.DOTALL)
# A quote is speech at the start of a line or after punctuation. Anything else ('He wrote "stop"
# on it') is a quotation inside the sentence.
_SPOKEN_QUOTE = re.compile(r'(?:^|(?<=[.!?:,…—]\s))["“„»«]([^"“”„«»\n]+)["”“«»]', re.MULTILINE)
# An option may be written in quotes and end with notes for the player ("I'll take it. [250 gold]").
_OPTION = re.compile(r"(?P<speech>[^\[\]`]*?)\s*(?P<notes>(?:\[[^\]\n]*\]\s*)*)")
_WHOLLY_QUOTED = re.compile(r'["“„»«]([^"“”„«»]*)["”“«»]')
_QUOTE_MARKS = re.compile(r'["“”„«»]')
# Names the story feed reads as a plain "Name:" label; any other name needs the bold label.
_PLAIN_NAME = re.compile(r"[^\W\d_][\w\s'’\-,.()]{1,59}")


def dialog_line(dialog: Optional[dict[str, Any]]) -> Optional[str]:
    """The prompt as story text spoken by the dialog's speaker; None without speaker or prompt."""
    if not dialog:
        return None
    speaker = re.sub(r"[*:\n]+", " ", str(dialog.get("speaker") or "")).strip()
    prompt = str(dialog.get("prompt") or "").strip()
    if not speaker or not prompt:
        return None
    label = f"{speaker}:" if _PLAIN_NAME.fullmatch(speaker) else f"**{speaker}:**"
    blocks: list[str] = []
    for part in _CODE_FENCE.split(prompt):
        blocks.extend([part] if part.startswith("```") else _text_blocks(part, label))
    return "\n\n".join(blocks)


def choice_text(dialog: dict[str, Any], label: str) -> str:
    """The picked option as it goes into the chat: quoted speech when it answers a speaker.

    Options of a dialog without a speaker (the buttons of a control panel) stay as written, and
    so do labels that are only a note, contain code or mix speech with an action.
    """
    match = _OPTION.fullmatch(label.strip())
    if dialog_line(dialog) is None or not match:
        return label
    speech = match["speech"].strip()
    quoted = _WHOLLY_QUOTED.fullmatch(speech)
    if quoted:
        speech = quoted[1].strip()
    if not speech or _SPOKEN_QUOTE.search(speech):
        return label
    speech = _QUOTE_MARKS.sub("'", speech)
    return f'"{speech}" {match["notes"]}'.strip()


def _text_blocks(text: str, label: str) -> list[str]:
    if not _SPOKEN_QUOTE.search(text):
        return [_spoken(line, label) for line in text.splitlines() if line.strip()]
    blocks: list[str] = []
    end = 0
    for match in _SPOKEN_QUOTE.finditer(text):
        blocks.append(text[end : match.start()].strip())
        blocks.append(_spoken(match.group(1), label))
        end = match.end()
    blocks.append(text[end:].strip())
    return [block for block in blocks if block]


def _spoken(text: str, label: str) -> str:
    # Inner double quotes would end the speech early.
    return f'{label} "{_QUOTE_MARKS.sub(chr(39), text.strip())}"'
