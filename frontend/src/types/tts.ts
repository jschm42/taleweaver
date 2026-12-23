/** Which story voices are read aloud automatically while Auto-Speak is on. */
export interface AutoSpeakSettings {
  gm: boolean
  protagonist: boolean
  npcs: boolean
  system: boolean
  readables: boolean
}

/**
 * Speech slots: the Game Master reads narration, readables and system notes; spoken character
 * lines (protagonist, NPCs) use the dialogue slot. Each slot has its own speech setup.
 */
export type TtsSlotName = 'narration' | 'dialogue'

export const TTS_SLOT_NAMES: TtsSlotName[] = ['narration', 'dialogue']

export const TTS_SLOT_META: Record<TtsSlotName, { label: string; description: string; icon: string }> = {
  narration: { label: 'Game Master', description: 'Scene descriptions, readables and system notes', icon: 'ra-crystal-ball' },
  dialogue: { label: 'Dialogue', description: 'Spoken lines of the protagonist and NPCs', icon: 'ra-double-team' },
}

/** One slot's speech setup (the admin settings and the in-game override use the same fields). */
export interface TtsSlotConfig {
  provider: string
  selected_model: string
  selected_voice: string
  elevenlabs_voice_id: string
  custom_openai_voice: string
  custom_openai_format: string
  custom_openai_instructions: string
  browser_voice: string
  browser_character_voices: string[]
  use_vocal_tags: boolean
  use_streaming: boolean
}

/** The session's chosen setups; a missing slot uses the admin setup. */
export type TtsSlotOverrides = Partial<Record<TtsSlotName, Partial<TtsSlotConfig>>>

export const DEFAULT_TTS_SLOT_CONFIG: TtsSlotConfig = {
  provider: 'google',
  selected_model: 'gemini-3.8-flash-tts',
  selected_voice: 'Puck',
  elevenlabs_voice_id: '',
  custom_openai_voice: '',
  custom_openai_format: 'mp3',
  custom_openai_instructions: '',
  browser_voice: '',
  browser_character_voices: [],
  use_vocal_tags: true,
  use_streaming: false,
}

const TTS_SLOT_TEXT_FIELDS = [
  'provider',
  'selected_model',
  'selected_voice',
  'elevenlabs_voice_id',
  'custom_openai_voice',
  'custom_openai_format',
  'custom_openai_instructions',
  'browser_voice',
] as const

/** Copies the known speech fields from untrusted data (API, localStorage); missing ones use defaults. */
export function normalizeTtsSlotConfig(raw: unknown): TtsSlotConfig {
  const source = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>
  const result: TtsSlotConfig = { ...DEFAULT_TTS_SLOT_CONFIG, browser_character_voices: [] }
  for (const key of TTS_SLOT_TEXT_FIELDS) {
    if (typeof source[key] !== 'string') continue
    const value = (source[key] as string).trim()
    // An empty model id is valid (OpenAI-compatible server's default); an empty provider is not.
    if (value || key !== 'provider') result[key] = value
  }
  if (Array.isArray(source.browser_character_voices)) {
    result.browser_character_voices = source.browser_character_voices.filter((v): v is string => typeof v === 'string' && !!v.trim()).map(v => v.trim())
  }
  for (const key of ['use_vocal_tags', 'use_streaming'] as const) {
    if (typeof source[key] === 'boolean') result[key] = source[key] as boolean
  }
  return result
}

/** The session's per-slot choices, without unknown keys or empty slots. */
export function normalizeTtsSlotOverrides(raw: unknown): TtsSlotOverrides {
  const source = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>
  const result: TtsSlotOverrides = {}
  for (const slot of TTS_SLOT_NAMES) {
    const entry = source[slot]
    if (entry && typeof entry === 'object' && Object.keys(entry).length) {
      result[slot] = normalizeTtsSlotConfig(entry)
    }
  }
  return result
}

/** The admin setup of a slot with the session's choice on top. */
export function effectiveTtsSlotConfig(base: TtsSlotConfig, override?: Partial<TtsSlotConfig>): TtsSlotConfig {
  return override ? normalizeTtsSlotConfig({ ...base, ...override }) : normalizeTtsSlotConfig(base)
}


export const DEFAULT_AUTO_SPEAK_SETTINGS: AutoSpeakSettings = {
  gm: true,
  protagonist: true,
  npcs: true,
  system: false,
  readables: false,
}

/** Profile defaults for new sessions: the voice channels plus the master switch. */
export interface TtsPreferences extends AutoSpeakSettings {
  enabled: boolean
}

export const DEFAULT_TTS_PREFERENCES: TtsPreferences = {
  enabled: true,
  ...DEFAULT_AUTO_SPEAK_SETTINGS,
}

export type AutoSpeakChannel = keyof AutoSpeakSettings

export const AUTO_SPEAK_CHANNELS: { key: AutoSpeakChannel; label: string; description: string; icon: string }[] = [
  { key: 'gm', label: 'Game Master', description: 'Narrator scene and event descriptions', icon: 'ra-crystal-ball' },
  { key: 'protagonist', label: 'Protagonist', description: 'Your own dialogue', icon: 'ra-player' },
  { key: 'npcs', label: 'NPCs', description: 'Non-player characters', icon: 'ra-double-team' },
  { key: 'readables', label: 'Readables', description: 'Books, scrolls and documents you open', icon: 'ra-book' },
  { key: 'system', label: 'System Messages', description: 'Dice rolls, status updates and system notes', icon: 'ra-perspective-dice-six' },
]

/** Copies the known flags from untrusted data (API, localStorage); missing flags use the defaults. */
export function normalizeAutoSpeakSettings(raw: unknown): AutoSpeakSettings | null {
  if (!raw || typeof raw !== 'object') return null
  const source = raw as Record<string, unknown>
  const result = { ...DEFAULT_AUTO_SPEAK_SETTINGS }
  for (const { key } of AUTO_SPEAK_CHANNELS) {
    if (typeof source[key] === 'boolean') result[key] = source[key] as boolean
  }
  return result
}

export function normalizeTtsPreferences(raw: unknown): TtsPreferences {
  const channels = normalizeAutoSpeakSettings(raw) ?? DEFAULT_AUTO_SPEAK_SETTINGS
  const enabled = (raw as Record<string, unknown> | null)?.enabled
  return { ...channels, enabled: typeof enabled === 'boolean' ? enabled : DEFAULT_TTS_PREFERENCES.enabled }
}
