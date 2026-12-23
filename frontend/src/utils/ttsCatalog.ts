/**
 * TTS provider, model and voice lists shared by the admin speech dialog and the in-game
 * Text to Speech tab (which configures the Game Master and dialogue slots).
 */

export const TTS_PROVIDER_OPTIONS = [
  { value: 'google', label: 'Google Cloud TTS' },
  { value: 'elevenlabs', label: 'ElevenLabs' },
  { value: 'custom_openai', label: 'OpenAI-compatible (local or hosted)' },
  { value: 'browser', label: 'Browser voice (free, local, for testing)' },
]

export const TTS_PROVIDER_SHORT_LABELS: Record<string, string> = {
  google: 'Google Cloud TTS',
  elevenlabs: 'ElevenLabs',
  custom_openai: 'OpenAI-compatible server',
  browser: 'Browser voice (free)',
}

export const GOOGLE_TTS_VOICES = [
  'Zephyr', 'Puck', 'Charon', 'Kore', 'Fenrir', 'Leda', 'Orus', 'Aoede', 'Callirrhoe',
  'Autonoe', 'Enceladus', 'Iapetus', 'Umbriel', 'Algieba', 'Despina', 'Erinome',
  'Algenib', 'Rasalgethi', 'Laomedeia', 'Achernar', 'Alnilam', 'Schedar', 'Gacrux',
  'Pulcherrima', 'Achird', 'Zubenelgenubi', 'Vindemiatrix', 'Sadachbia', 'Sadaltager', 'Sulafat',
]

export const GOOGLE_TTS_MODELS = [
  { value: 'gemini-3.8-flash-tts', label: 'Gemini 3.8 Flash TTS' },
  { value: 'gemini-3.8-flash-lite-tts', label: 'Gemini 3.8 Flash Lite TTS' },
]

export function ttsProviderLabel(provider: string): string {
  return TTS_PROVIDER_SHORT_LABELS[provider] ?? provider
}

/** Models that understand audio tags; other models would read them aloud. */
export function ttsSupportsVocalTags(provider: string, model: string): boolean {
  if (provider === 'google') return true
  if (provider === 'elevenlabs') return model === 'eleven_v3' || model.startsWith('eleven_v4')
  return false
}
