# Two Speech Slots (Game Master Narration / Dialogue)

Speech is configured per *slot*:

| Slot | Reads | Admin storage |
| --- | --- | --- |
| `narration` | Game Master narration, readables, system messages | top-level keys of `ServerSettings.tts_settings` |
| `dialogue` | Spoken lines of the protagonist and NPCs (paragraphs with a speaker label) | nested `tts_settings["dialogue"]` while `tts_settings["use_separate_dialogue"]` is on |

With `use_separate_dialogue` off, the dialogue slot uses the narration setup — current behaviour,
and the default for existing installations. The stored `dialogue` values are kept while the switch
is off, so turning it back on restores them.

## Slot fields

`backend/engine/audio/tts_slots.py` defines `TTS_SLOT_FIELDS`: `provider`, `selected_model`,
`selected_voice`, `elevenlabs_voice_id`, `custom_openai_voice`, `custom_openai_format`,
`custom_openai_instructions`, `browser_voice`, `browser_character_voices`, `use_vocal_tags`,
`use_streaming`. Server-wide values are not part of a slot: API keys (per key policy), the
OpenAI-compatible speech server URL (`custom_openai_url`), and the playback switches `enabled`,
`auto_speak` and `speech_rate` (top level).

## Admin (Admin → Speech)

* **Game Master (narration)** card edits the top-level slot.
* **Dialogue** card has the *Separate setup for dialogue* switch; when on it shows the same fields
  for the dialogue slot and its own **Test dialogue speech** button. The speech server URL is shared.
* `POST /api/settings/tts` (`TTSSettingsPayload`) accepts `use_separate_dialogue` and `dialogue`
  (`TTSSlotPayload`); `normalize_tts_settings()` fills missing dialogue fields from the narration
  slot and never copies `custom_openai_url` into the dialogue block.
* `POST /api/settings/test-tts?slot=…` / `POST /api/tts/test-connection?slot=…` test one slot.

## In-game (Session Settings → Text to Speech)

The **Speech voices** section shows both slots with the provider, voice and model the session
actually uses (admin setup or the session's own choice). Choosing a different **provider** is
limited to the providers the caller can use: `GET /api/settings` returns `available_tts_providers`
(browser always, `custom_openai` once a server URL is configured, the others when the key policy
lets the caller use them) and `tts_slots` (per-slot provider, browser speech, streaming, vocal
tags). Keys and the speech server URL cannot be changed in-game.

Saving stores the slot setup on the session: `PATCH /api/adventures/sessions/{id}` with
`tts_slots` (the same shape as the admin slot fields). The backend cleans it through
`clean_slot_overrides()` and keeps it in `SessionState.entity_states["__tts_slots__"]`; the sheet
exposes it as `tts_slots`. A slot without an entry uses the admin setup; **Admin default** removes
the entry.

## Request routing

* The client splits narration into segments (`frontend/src/services/ttsText.ts`): a paragraph with
  a speaker label is a `dialogue` segment, everything else `narration`. Speaker labels that name
  no character (`System`, `Game Master`, `Narrator`, `GM`) stay in the narration slot
  (`slotForSpeaker`), and a speaker passed through the speak options (auto-speak NPC lines, duel
  remarks, interludes) counts as well.
* `POST /api/tts/generate` and `POST /api/tts/stream` take `slot` (`narration` when missing) and
  optionally `session_id`. `_resolve_tts_config(slot, session_id)` merges admin slot profile and
  the session's override (`merge_slot_override`) and resolves the caller's key for that provider.
  `/tts/stream` only streams ElevenLabs, so a non-ElevenLabs slot answers 409 and the client uses
  whole clips for that slot.
* The client tracks streaming and browser speech per slot (`audioService.setSlotProviders`).
* The narrator prompt asks for vocal tags when either slot renders them
  (`prompt_vocal_direction`); each request strips tags its provider cannot use.
* Voice casting (`voice_casting.resolve_voice_setup`) and `/api/tts/voices` follow the dialogue
  slot provider; duel remarks (`cards/banter.py`) use it for their vocal direction.
