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
`auto_speak`, `speech_rate` and `elevenlabs_voice_settings` (top level).

## ElevenLabs voice parameters

`elevenlabs_voice_settings` holds one set for the whole server; both slots and every character use
it (`backend/engine/audio/elevenlabs_voice_settings.py`). Admins set it in Admin → Speech, on a card
that appears while a slot uses ElevenLabs. `request_voice_settings` sends only what the model
supports:

| Parameter | Range | Default | Sent to |
| --- | --- | --- | --- |
| `stability` | 0–1 | 0.5 | all models; rounded to 0, 0.5 or 1 for `eleven_v3` |
| `similarity_boost` | 0–1 | 0.75 | all models |
| `clone_strength` | 0–1 or `null` | `null` (ElevenLabs decides) | `eleven_v4*`; has an effect only on professional clones |
| `style` | 0–1 | 0 | models other than v3 and v4, when changed |
| `speed` | 0.7–1.2 | 1 | models other than v3 and v4, when changed |
| `use_speaker_boost` | on / off | on | models other than v3 and v4, when changed |

These values replace the settings stored with the voice in the ElevenLabs account for the request.

## Admin (Admin → Speech)

* **Game Master (narration)** card edits the top-level slot and asks for its narrator voice.
* **Dialogue** card has the *Separate setup for dialogue* switch; when on it shows the same fields
  for the dialogue slot and its own **Test dialogue speech** button. Its voice is the fallback for
  characters without a voice of their own (voice list / Character voices mapping); with the
  browser provider the card only picks the *character voices*. The speech server URL is shared.
  Stored ids of retired ElevenLabs voices (narrator, characters, voice mapping) are read as their
  successor (`engine/audio/retired_voices.py`).
  A tip on the card recommends a cheaper model for the Game Master and a better one for dialogue:
  dialogue carries the emotion tags that usually only better models perform well, while narration
  is more even in tone. This saves speech tokens.
* `POST /api/settings/tts` (`TTSSettingsPayload`) accepts `use_separate_dialogue` and `dialogue`
  (`TTSSlotPayload`); `normalize_tts_settings()` fills missing dialogue fields from the narration
  slot and never copies `custom_openai_url` into the dialogue block.
* `POST /api/settings/test-tts?slot=…` / `POST /api/tts/test-connection?slot=…` test one slot.

## In-game (Session Settings → Text to Speech)

Players do not configure providers, voices or models: speech setup is server-wide (Admin →
Speech). The in-game tab only switches Auto-Speak on or off and picks which kinds of passages are
read aloud (`Read aloud`: Game Master, Protagonist, NPCs, Readables, System messages). The client
learns the provider of each slot from `GET /api/settings` → `tts_slots` (provider, browser speech,
streaming, vocal tags) and plays accordingly.

## Request routing

* The client splits narration into segments (`frontend/src/services/ttsText.ts`): a paragraph with
  a speaker label is a `dialogue` segment, everything else `narration`. Speaker labels that name
  no character (`System`, `Game Master`, `Narrator`, `GM`) stay in the narration slot
  (`slotForSpeaker`), and a speaker passed through the speak options (auto-speak NPC lines, duel
  remarks, interludes) counts as well.
* `POST /api/tts/generate` and `POST /api/tts/stream` take `slot` (`narration` when missing);
  `_resolve_tts_config(slot)` reads the admin slot profile (`slot_profile`) and resolves the
  caller's key for that provider. `/tts/stream` only streams ElevenLabs, so a non-ElevenLabs slot
  answers 409 and the client uses whole clips for that slot.
* The client tracks streaming and browser speech per slot (`audioService.setSlotProviders`).
* The narrator prompt asks for vocal tags when either slot renders them
  (`prompt_vocal_direction`); each request strips tags its provider cannot use.
* Voice casting (`voice_casting.resolve_voice_setup`) and `/api/tts/voices` follow the dialogue
  slot provider; duel remarks (`cards/banter.py`) use it for their vocal direction.
