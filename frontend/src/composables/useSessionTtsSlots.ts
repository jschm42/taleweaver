import { computed, ref, watch, type Ref } from 'vue'
import { audioService } from '@/services/audioService'
import { setBrowserVoicePreferences } from '@/services/browserTts'
import { configState } from '@/store/config'
import {
  TTS_SLOT_NAMES,
  effectiveTtsSlotConfig,
  normalizeTtsSlotOverrides,
  type TtsSlotConfig,
  type TtsSlotName,
  type TtsSlotOverrides,
} from '@/types/tts'

/** Last values pushed into the audio service, so the same setup is not applied twice. */
let lastSyncSignature = ''

/**
 * Pushes the effective speech setups (admin defaults + session choice) into the audio service,
 * which decides per segment whether its provider streams or speaks through the browser.
 */
function syncAudioService(slots: Record<TtsSlotName, TtsSlotConfig>): void {
  const signature = TTS_SLOT_NAMES.map(
    (slot) => `${slots[slot].provider}|${slots[slot].browser_voice}|${slots[slot].browser_character_voices.join(',')}`,
  ).join(';')
  if (signature === lastSyncSignature) return
  lastSyncSignature = signature
  audioService.resetProviderCapabilities()
  audioService.setSlotProviders({ narration: slots.narration.provider, dialogue: slots.dialogue.provider })
  for (const slot of TTS_SLOT_NAMES) {
    setBrowserVoicePreferences(
      { narrator: slots[slot].browser_voice, characters: slots[slot].browser_character_voices },
      slot,
    )
  }
}

/**
 * Speech setup of the running session. The admin settings of Admin -> Speech are the defaults;
 * the session's own choice (in-game Text to Speech tab) wins per slot. A missing slot uses the default.
 */
export function useSessionTtsSlots(sheet: Ref<any>) {
  const ttsSlotOverrides = ref<TtsSlotOverrides>(normalizeTtsSlotOverrides(sheet.value?.tts_slots))

  const effectiveSlots = computed<Record<TtsSlotName, TtsSlotConfig>>(() => ({
    narration: effectiveTtsSlotConfig(configState.ttsSlotDefaults.narration, ttsSlotOverrides.value.narration),
    dialogue: effectiveTtsSlotConfig(configState.ttsSlotDefaults.dialogue, ttsSlotOverrides.value.dialogue),
  }))

  watch(
    () => sheet.value?.tts_slots,
    (stored) => {
      ttsSlotOverrides.value = normalizeTtsSlotOverrides(stored)
    },
  )

  watch(effectiveSlots, (slots) => syncAudioService(slots), { immediate: true })

  /** Applies the choice locally and returns the value to store on the session. */
  function applyTtsSlots(overrides: TtsSlotOverrides): TtsSlotOverrides {
    const cleaned = normalizeTtsSlotOverrides(overrides)
    ttsSlotOverrides.value = cleaned
    return cleaned
  }

  return { ttsSlotOverrides, effectiveSlots, applyTtsSlots }
}
