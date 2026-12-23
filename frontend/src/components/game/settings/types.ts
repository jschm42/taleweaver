import type { SkinPreference } from '@/skins/skinRegistry'
import type { TextDensity } from '@/skins/useTextDensity'
import type { NarrationStyle } from './narrationStyles'
import type { AutoSpeakSettings, TtsSlotOverrides } from '@/types/tts'

export type SessionSettingsPayload = {
  turns: number
  narrationStyle: NarrationStyle
  enableCompression: boolean
  npcChatter: boolean
  silentProtagonist: boolean
  autoSpeech: boolean
  autoSpeakSettings: AutoSpeakSettings
  /** Speech setup per slot chosen for this session (empty = admin setup). */
  ttsSlots: TtsSlotOverrides
  language: string
  skin: SkinPreference
  density: TextDensity
  textScale: number
  sceneSidebar: boolean
}

export type SettingsTabId = 'memory' | 'speech' | 'music' | 'translation' | 'display'
