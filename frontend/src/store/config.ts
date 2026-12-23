import { reactive } from 'vue'
import { api } from '@/composables/useApi'
import { authState } from '@/store/auth'
import {
  TTS_SLOT_NAMES,
  normalizeTtsSlotConfig,
  type TtsSlotConfig,
  type TtsSlotName,
} from '@/types/tts'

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
  /** Admin speech setup per slot (Game Master narration / dialogue); the in-game Text to Speech tab overrides it. */
  ttsSlotDefaults: {
    narration: normalizeTtsSlotConfig(null),
    dialogue: normalizeTtsSlotConfig(null),
  } as Record<TtsSlotName, TtsSlotConfig>,
  /** TTS providers the player may pick in the in-game Text to Speech tab (server key or keyless). */
  ttsProviders: [] as string[],
  isTalewyrdEnabled: false,
  lastErrorMessage: '' as string
})

/** The admin setup of one slot (the dialogue slot inherits the narration setup while not separate). */
function slotDefaultsOf(tts: Record<string, any>, slot: TtsSlotName): TtsSlotConfig {
  if (slot === 'dialogue' && tts?.use_separate_dialogue) {
    return normalizeTtsSlotConfig({ ...tts, ...(tts.dialogue ?? {}) })
  }
  return normalizeTtsSlotConfig(tts)
}

/** Stores the admin slot setups and providers and returns the provider per slot. */
function syncTtsSlotDefaults(
  tts: Record<string, any>,
  slots: Record<string, { provider?: string }> | undefined,
  providers: string[] | undefined,
): Record<TtsSlotName, string> {
  const slotProviders = { narration: 'google', dialogue: 'google' } as Record<TtsSlotName, string>
  for (const slot of TTS_SLOT_NAMES) {
    const defaults = slotDefaultsOf(tts, slot)
    configState.ttsSlotDefaults[slot] = defaults
    slotProviders[slot] = String(slots?.[slot]?.provider || defaults.provider || 'google')
  }
  configState.ttsProviders = Array.isArray(providers) ? [...providers] : []
  return slotProviders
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
      const slotProviders = syncTtsSlotDefaults(tts, data.tts_slots, data.available_tts_providers)
      audioService.setSlotProviders(slotProviders)
      const { setBrowserVoicePreferences } = await import('@/services/browserTts')
      for (const slot of TTS_SLOT_NAMES) {
        const defaults = configState.ttsSlotDefaults[slot]
        setBrowserVoicePreferences({
          narrator: defaults.browser_voice,
          characters: defaults.browser_character_voices,
        }, slot)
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

