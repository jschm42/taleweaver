"""Successors of ElevenLabs voices that no longer exist.

ElevenLabs' "Default voices" expire on 2026-12-31. Adventures, characters, saved games and server
settings still hold their ids, so stored ids are translated when they are read (nothing is
rewritten in the database). The successors are the ones ElevenLabs names, except:

* Callum: the id in ElevenLabs' table is not in the Voice Library, so the library voice "Callum 2.0".
* Aria and Charlotte: removed earlier without a named successor, replaced by similar library voices.
"""

from __future__ import annotations

from typing import Final, NamedTuple


class RetiredVoice(NamedTuple):
    name: str
    id: str
    successor_id: str


RETIRED_VOICES: Final = (
    RetiredVoice("Aria", "9BWtsMINqrJLrRacOk9x", "jRpEDPq2J2Sawjsff6HC"),
    RetiredVoice("Sarah", "EXAVITQu4vr4xnSDxMaL", "OZ0L6eISlOejga3XjDFt"),
    RetiredVoice("Laura", "FGY2WhTYpPnrIDTdsKH5", "WQP7cQUF5aAS6Axh5yaa"),
    RetiredVoice("Charlotte", "XB0fDUnXU5powFXDhCwa", "VFtE8ZLPAiwu8dsGCy5l"),
    RetiredVoice("Alice", "Xb7hH8MSUJpSbSDYk0k2", "BFd5oBc2DDna33pSi4Gf"),
    RetiredVoice("Matilda", "XrExE9yKIg1WjnnlVkGX", "QtY3JBOUKEB5xzrRfOKc"),
    RetiredVoice("Jessica", "cgSgspJ2msm6clMCkdW9", "g7LVvkPWALzPxOQbF6OE"),
    RetiredVoice("Lily", "pFZP5JQG7iQjIQuC4Bku", "22N9cF8z0o7y23njdyaY"),
    RetiredVoice("Roger", "CwhRBWXzGAHq8TQ4Fs17", "gOupLcAkjEnguROwi4oS"),
    RetiredVoice("Charlie", "IKne3meq5aSn9XLyUdCD", "jSuBIjxMKhqIfb0wCK1F"),
    RetiredVoice("George", "JBFqnCBsd6RMkjVDRZzb", "6WwXjDDEMyNmFG95zycZ"),
    RetiredVoice("Callum", "N2lVS1w4EtoT3dr4eOWO", "5OSluWlAJntR1KG2pWaB"),
    RetiredVoice("Liam", "TX3LPaxmHKxFdv7VOQHJ", "ktkP7Nsj67dw2zcplQYt"),
    RetiredVoice("Will", "bIHbv24MWmeRgasZH58o", "7QN34D2r3hCNwbOYIeK0"),
    RetiredVoice("Eric", "cjVigY5qzO86Huf0OWal", "l7kNoIfnJKPg7779LI2t"),
    RetiredVoice("Chris", "iP95p4xoKVk53GoZ742B", "AaOhDHYJ1XLZk74lXhdE"),
    RetiredVoice("Brian", "nPczCjzI2devNBz1zQrb", "8dEUmyPMdDdK91vboYih"),
    RetiredVoice("Daniel", "onwK4e9ZLuTAKqWW03F9", "fnYMz3F5gMEDGMWcH1ex"),
    RetiredVoice("Bill", "pqHfZKP75CvOlQylNhV4", "FrS6cKLB1wg4WYgPa9GW"),
    RetiredVoice("River", "SAz9YHcvj6GT2YYXdXww", "dvbL7qkNGZY1IqPGZAjM"),
    # Never in our voice list, but may be set as narrator or as a character's own voice id.
    RetiredVoice("Harry", "SOYHLrjzK2X1ezoPC6cr", "10NkTYmU7tSz3Kkl3Lex"),
)

SUCCESSOR_IDS: Final[dict[str, str]] = {voice.id: voice.successor_id for voice in RETIRED_VOICES}
_SUCCESSOR_BY_NAME: Final = {voice.name.lower(): voice.successor_id for voice in RETIRED_VOICES}


def current_voice_id(voice_id: str) -> str:
    """The successor of a retired voice id; every other value unchanged."""
    return SUCCESSOR_IDS.get(voice_id, voice_id)


def successor_by_name(name: str) -> str | None:
    """The successor id for a retired voice's name (older blueprints name voices)."""
    return _SUCCESSOR_BY_NAME.get(name.strip().lower())
