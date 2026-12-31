/**
 * The server-wide ElevenLabs voice parameters (Admin → Speech), shared by both speech slots.
 * The backend sends only what a model supports (`backend/engine/audio/elevenlabs_voice_settings.py`).
 */

export interface ElevenLabsVoiceSettings {
  stability: number
  similarity_boost: number
  /** null = ElevenLabs decides. */
  clone_strength: number | null
  style: number
  speed: number
  use_speaker_boost: boolean
}

export const ELEVENLABS_VOICE_DEFAULTS: Readonly<ElevenLabsVoiceSettings> = {
  stability: 0.5,
  similarity_boost: 0.75,
  clone_strength: null,
  style: 0,
  speed: 1,
  use_speaker_boost: true,
}

const isV3 = (model: string): boolean => model.startsWith('eleven_v3')
const isV4 = (model: string): boolean => model.startsWith('eleven_v4')

interface SpeechSlot {
  provider?: string
  selected_model?: string
}

/** The models of the speech slots that ElevenLabs speaks right now. */
export function elevenLabsModels(
  form: SpeechSlot & { use_separate_dialogue?: boolean; dialogue?: SpeechSlot },
): string[] {
  const slots: SpeechSlot[] = form.use_separate_dialogue && form.dialogue ? [form, form.dialogue] : [form]
  return slots
    .filter((slot) => slot.provider === 'elevenlabs')
    .map((slot) => slot.selected_model || 'eleven_v4')
}

/** Which parameters have an effect with at least one of the models. */
export function voiceSettingSupport(models: string[]): { clone: boolean; delivery: boolean; coarseStability: boolean } {
  return {
    clone: models.some(isV4),
    delivery: models.some((model) => !isV3(model) && !isV4(model)),
    coarseStability: models.some(isV3),
  }
}
