"""Deterministic voice casting: gives every NPC a fitting voice that differs from its neighbours.

Voices come from the curated voice list (see ``elevenlabs_voices``), whatever the speech provider:
ElevenLabs speaks the list ids, Google TTS and the OpenAI-compatible server the voices the admin
mapped to them (``voice_provider_map``; unmapped voices fall back to the narrator voice). Voices are
picked by the gender implied in the NPC's description, avoiding voices that sound like the
narrator and voices already used by other NPCs. Every NPC ranks the voices by its own id
(``_preference``), so characters keep their voice when an NPC joins or the voice list changes; only
an NPC whose voice is taken or gone moves on to its next choice.
An NPC whose stored voice was removed from the list uses the narrator voice.

A session keeps the voices it has once cast (``keep_session_voices``): they are stored on its own
NPC rows and avatar, so nothing that happens later (new characters, another narrator voice, a new
voice list) changes a voice the player already knows.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Sequence
from typing import Any, Final, NamedTuple, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.api_keys import resolve_api_key
from backend.core.global_settings import SettingsSource, read_server_settings
from backend.engine.audio.elevenlabs_voices import VoiceOption, custom_voice_id, load_voice_catalog
from backend.engine.audio.retired_voices import current_voice_id
from backend.engine.audio.tts_slots import DIALOGUE_SLOT, slot_profile
from backend.engine.audio.voice_provider_map import effective_voice_map, voices_sounding_like
from backend.models.avatar import Avatar
from backend.models.game_session import GameSession

NPC_VOICE_PROVIDER: Final = "elevenlabs"
# Key of the protagonist in the voice metadata (NPC ids are upper-case slugs, never this).
PROTAGONIST_VOICE_KEY: Final = "__protagonist__"

_FEMALE_WORDS: Final = re.compile(
    r"\b(?:she|her|hers|herself|woman|women|girl|lady|queen|mother|sister|daughter|wife|"
    r"grandmother|matron|priestess|witch|madam|duchess|princess|female|widow|niece|aunt)\b",
    re.I,
)
_MALE_WORDS: Final = re.compile(
    r"\b(?:he|him|his|himself|man|men|boy|lord|king|father|brother|son|husband|grandfather|"
    r"priest|sir|duke|prince|male|widower|nephew|uncle|guy)\b",
    re.I,
)


class CastingCandidate(NamedTuple):
    npc_id: str
    description: str = ""
    voice: Optional[str] = None


class VoiceSetup(NamedTuple):
    provider: str
    narrator_voice: str
    voices: list[VoiceOption]
    # List voice ids the provider speaks with the narrator voice (never cast to characters).
    reserved: tuple[str, ...] = ()
    # Speech is switched on in the server settings.
    enabled: bool = False


def infer_voice_gender(text: str) -> Optional[str]:
    """``female``/``male`` when the description's wording clearly leans one way, else ``None``."""
    female = len(_FEMALE_WORDS.findall(text or ""))
    male = len(_MALE_WORDS.findall(text or ""))
    if female == male:
        return None
    return "female" if female > male else "male"


def _preference(npc_id: str, voice_id: str) -> int:
    """How much an NPC "likes" a voice: fixed per pair, whatever else is in the cast or list."""
    return int.from_bytes(hashlib.sha256(f"{npc_id}|{voice_id}".encode()).digest()[:8])


def _pick_voice(
    candidate: CastingCandidate, voices: Sequence[VoiceOption], blocked: set[str]
) -> str:
    gender = infer_voice_gender(candidate.description)
    matching = [v["id"] for v in voices if gender is None or v["gender"] in (gender, None)]
    matching = matching or [v["id"] for v in voices]
    free = [voice_id for voice_id in matching if voice_id not in blocked] or matching
    return max(free, key=lambda voice_id: _preference(candidate.npc_id, voice_id))


def _playable_stored_voice(voice: Optional[str], known: set[str]) -> Optional[str]:
    """Custom voices are always used; list voices only while they (or their successor) are listed."""
    if custom := custom_voice_id(voice):
        return custom
    current = current_voice_id(voice or "")
    return current if current in known else None


def cast_voices(
    candidates: Sequence[CastingCandidate],
    voices: Sequence[VoiceOption],
    reserved: Iterable[str] = (),
) -> dict[str, Optional[str]]:
    """Maps every NPC id to a playable voice id; ``None`` means the narrator voice.

    A custom voice ("custom:<id>") is always used, a voice from the list is kept, a voice no longer
    in the list falls back to the narrator voice, and NPCs without any voice get one cast.
    """
    known = {v["id"] for v in voices}
    blocked = {voice for voice in reserved if voice}
    blocked.update(v for c in candidates if (v := _playable_stored_voice(c.voice, known)))
    cast: dict[str, Optional[str]] = {}
    for candidate in candidates:
        if candidate.voice:
            cast[candidate.npc_id] = _playable_stored_voice(candidate.voice, known)
            continue
        if not known:
            cast[candidate.npc_id] = None
            continue
        voice_id = _pick_voice(candidate, voices, blocked)
        blocked.add(voice_id)
        cast[candidate.npc_id] = voice_id
    return cast


def cast_npc_voices(
    setup: VoiceSetup, candidates: Sequence[CastingCandidate]
) -> dict[str, Optional[str]]:
    """Per-NPC list voices (``None`` = narrator voice), avoiding the narrator's own voice."""
    return cast_voices(candidates, setup.voices, reserved=setup.reserved)


def provider_api_key(provider: str, source: Optional[SettingsSource]) -> Optional[str]:
    """The key for ``provider`` per the key policy (personal, env or stored server key).

    ``source`` is a user with the settings overlay (effective keys) or the server row.
    Raises ``PersonalKeyRequiredError`` when the provider is unavailable for that user.
    """
    return resolve_api_key(source.encrypted_api_keys if source else None, provider)


def _narrator_voice(provider: str, tts_settings: dict[str, Any]) -> str:
    keys = {NPC_VOICE_PROVIDER: "elevenlabs_voice_id", "custom_openai": "custom_openai_voice"}
    return str(tts_settings.get(keys.get(provider, "selected_voice")) or "")


async def resolve_voice_setup(db: AsyncSession) -> VoiceSetup:
    """Dialogue TTS provider, its narrator voice, the voice list and the voices to keep free."""
    server = await read_server_settings(db)
    tts_settings = server.tts_settings or {}
    # Character voices are spoken lines, so they follow the dialogue slot's provider.
    profile = slot_profile(tts_settings, DIALOGUE_SLOT)
    provider = str(profile.get("provider") or "google").lower()
    narrator = _narrator_voice(provider, profile)
    voices = load_voice_catalog()
    voice_map = effective_voice_map(server.voice_provider_map, voices)
    reserved = tuple(voices_sounding_like(voice_map, provider, narrator))
    enabled = str(tts_settings.get("enabled") or "").lower() in ("true", "1")
    return VoiceSetup(provider, narrator, voices, reserved, enabled)


async def load_protagonist(
    db: AsyncSession, template_id: Optional[str], session_id: Optional[str]
) -> Optional[Any]:
    """The session's avatar, else the adventure's preselected character (as an avatar view)."""
    if session_id:
        avatar_id = (
            await db.execute(select(GameSession.avatar_id).where(GameSession.id == session_id))
        ).scalar_one_or_none()
        return await db.get(Avatar, avatar_id) if avatar_id else None
    # Imported here: the character modules import the voice helpers of this package.
    from backend.engine.characters.character_view import CharacterAvatar
    from backend.engine.characters.presets import find_preset
    from backend.engine.characters.roster import load_roster
    from backend.models.adventure_template import AdventureTemplate

    adventure = await db.get(AdventureTemplate, template_id) if template_id else None
    if adventure is None:
        return None
    characters, selection = await load_roster(db, adventure)
    character = find_preset(characters, selection["default_hero_id"])
    return CharacterAvatar(adventure, character) if character else None


def protagonist_candidate(avatar: Avatar) -> CastingCandidate:
    text = f"{avatar.name} {avatar.description or ''} {avatar.character or ''}"
    return CastingCandidate(PROTAGONIST_VOICE_KEY, text, avatar.voice)


def keep_session_voices(speakers: Iterable[tuple[Any, Optional[str]]]) -> None:
    """Stores cast voices on the session's rows (NPCs, avatar) that have none yet."""
    for row, voice in speakers:
        if voice and not row.voice:
            row.voice = voice


async def cast_adventure_voices(
    db: AsyncSession,
    npcs: Sequence[Any],
    template_id: Optional[str],
    session_id: Optional[str],
    *,
    keep: bool = False,
) -> tuple[dict[str, Optional[str]], Optional[dict[str, Any]]]:
    """Voices for the NPCs and the protagonist (cast together, so they all differ).

    Returns the voice per NPC id and the protagonist's metadata entry (``None`` without avatar),
    stored under ``PROTAGONIST_VOICE_KEY`` so the player's own lines get their voice too.
    ``keep`` stores the voices on the session's rows while speech is on; the caller commits.
    """
    protagonist = await load_protagonist(db, template_id, session_id)
    candidates = [protagonist_candidate(protagonist)] if protagonist else []
    candidates += [
        CastingCandidate(npc.id, f"{npc.name} {npc.description} {npc.character or ''}", npc.voice)
        # Oldest first: an NPC that joins later must not take the voice of one already heard.
        for npc in sorted(npcs, key=lambda row: row.pk or 0)
    ]
    setup = await resolve_voice_setup(db)
    voices = cast_npc_voices(setup, candidates)
    # Without speech nobody has heard a voice, and the narrator's may not be chosen yet.
    if keep and session_id and setup.enabled:
        keep_session_voices((npc, voices.get(npc.id)) for npc in npcs)
        if protagonist:
            keep_session_voices([(protagonist, voices.get(PROTAGONIST_VOICE_KEY))])
    if not protagonist:
        return voices, None
    return voices, {
        "name": protagonist.name,
        "description": protagonist.description or "",
        "image_url": protagonist.profile_image,
        "voice": voices.get(PROTAGONIST_VOICE_KEY),
        "entity_type": "PROTAGONIST",
    }
