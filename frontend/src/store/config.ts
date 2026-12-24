import { reactive } from 'vue'
import { api } from '@/composables/useApi'
import { authState } from '@/store/auth'
import { TTS_SLOT_NAMES, type TtsSlotName } from '@/types/tts'

export interface MissingPersonalKey {
  id: string
  reason: 'missing' | 'disabled'
  message: string
}

export const configState = reactive({
  appVersion: '0.0.0-loading' as string,
  isLoaded: false,
  hasLlmConfig: false,
  hasT2iConfig: false,
  /** Chat passes the player cannot run until they add an own key (or the admin enables it). */
  missingPersonalKeys: [] as MissingPersonalKey[],
  isBackendReachable: true,
  isTtsEnabled: false,
  isTalewyrdEnabled: false,
  lastErrorMessage: '' as string
})

/** Browser voice names of one slot (`browser_voice`, `browser_character_voices`). */
function browserVoicePreferences(
  tts: Record<string, any>,
  slot: TtsSlotName,
): { narrator: string; characters: string[] } {
  const source = slot === 'dialogue' && tts?.use_separate_dialogue ? { ...tts, ...(tts.dialogue ?? {}) } : tts
  return {
    narrator: typeof source?.browser_voice === 'string' ? source.browser_voice : '',
    characters: Array.isArray(source?.browser_character_voices) ? source.browser_character_voices : [],
  }
}

/** The provider of each speech slot (the server's slot summaries, else the raw settings). */
function slotProvidersOf(
  tts: Record<string, any>,
  slots: Record<string, { provider?: string }> | undefined,
): Record<TtsSlotName, string> {
  const providers = { narration: 'google', dialogue: 'google' } as Record<TtsSlotName, string>
  for (const slot of TTS_SLOT_NAMES) {
    const fallback = slot === 'dialogue' && tts?.use_separate_dialogue ? tts.dialogue?.provider : tts?.provider
    providers[slot] = String(slots?.[slot]?.provider || fallback || 'google').toLowerCase()
  }
  return providers
}

const VERSION_PLACEHOLDER = '0.0.0-loading'

export function isAppVersionKnown(): boolean {
  return configState.appVersion !== VERSION_PLACEHOLDER
}

/** Loads the version from the public bootstrap endpoint (works without a token). */
export async function loadPublicAppVersion() {
  if (isAppVersionKnown()) {
    return
  }
  try {
    const bootstrap = await api.getBootstrapStatus()
    if (bootstrap.app_version) {
      configState.appVersion = bootstrap.app_version
    }
  } catch (error) {
    console.error('Failed to load app version:', error)
  }
}

export async function refreshConfig() {
  // Settings endpoint is protected; skip until a token exists.
  if (!authState.token) {
    return
  }

  try {
    const data = await api.getSettings({ includeAvailableConstants: false })
    if (data.app_version) {
      configState.appVersion = data.app_version
    }
    
    configState.hasLlmConfig = !!data.is_llm_configured
    configState.hasT2iConfig = !!data.is_t2i_configured
    configState.missingPersonalKeys = data.missing_personal_keys || []
    const tts = data.tts_settings as any
    configState.isTtsEnabled = !!tts?.enabled
    configState.isTalewyrdEnabled = Boolean(
      (data.game_settings as Record<string, unknown> | undefined)?.talewyrd_enabled,
    )
    
    // Synchronize audio service state with the latest user preferences from DB
    const { audioService } = await import('@/services/audioService')
    if (tts) {
      // The providers may have changed: find out again whether they stream.
      audioService.resetProviderCapabilities()
      const slotProviders = slotProvidersOf(tts, data.tts_slots)
      audioService.setSlotProviders(slotProviders)
      const { setBrowserVoicePreferences } = await import('@/services/browserTts')
      for (const slot of TTS_SLOT_NAMES) {
        setBrowserVoicePreferences(browserVoicePreferences(tts, slot), slot)
      }
      if (typeof tts.speech_rate === 'number') {
        audioService.speechRate.value = tts.speech_rate
      }
      // Speech starts on its own when TTS is usable (enabled + provider key) and the admin
      // has "start automatically" on; players can still switch it off.
      // Browser speech and OpenAI-compatible speech servers (key optional) need no vault key.
      const narrationProvider = slotProviders.narration
      const keyless = narrationProvider === 'browser' || narrationProvider === 'custom_openai'
      const ttsConfigured = !!tts.enabled && (keyless || !!data.keys?.[narrationProvider])
      audioService.applyAutoSpeechDefault(ttsConfigured && tts.auto_speak !== false)
    }
    
    configState.isLoaded = true
  } catch (error) {
    console.error('Failed to refresh config:', error)
  }
}

