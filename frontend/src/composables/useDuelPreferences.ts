import { computed, ref, watch, type Ref, type WritableComputedRef } from 'vue'
import { audioService } from '@/services/audioService'
import { isSkinId, type SkinId } from '@/skins/skinRegistry'
import { configState } from '@/store/config'

const PREFIX = 'taleweaver.talewyrd.'

export interface DuelPreferences {
  fast: Ref<boolean>
  autoTts: WritableComputedRef<boolean>
  /** Whether new duels ask for AI remarks of the fighter cards. */
  fighterRemarks: Ref<boolean>
  /** Whether the opponent of new duels plays in character. */
  inCharacter: Ref<boolean>
  /** Auto-TTS also speaks the fighters' remarks. */
  fighterTts: Ref<boolean>
  /** Preset ids of the dice both sides roll; empty = the server's default set. */
  dice: Ref<string[]>
  /** Design of a duel without an own arena. */
  arenaStyle: Ref<SkinId>
  /** The own arena new duels are played in; empty = the plain design `arenaStyle`. */
  arenaId: Ref<string>
}

function read(key: string): string | null {
  try {
    return window.localStorage.getItem(PREFIX + key)
  } catch {
    return null
  }
}

function write(key: string, value: string): void {
  try {
    window.localStorage.setItem(PREFIX + key, value)
  } catch {
    // Storage is unavailable (private mode): the choice lasts until the page closes.
  }
}

function storedSwitch(key: string, fallback = false): Ref<boolean> {
  const raw = read(key)
  const state = ref(raw === null ? fallback : raw === '1')
  watch(state, (on) => write(key, on ? '1' : '0'))
  return state
}

/** The player's duel settings, remembered in this browser. */
export function useDuelPreferences(): DuelPreferences {
  const storedTts = read('auto_tts')
  // Until the player decides, duels follow the auto-speak setting of the profile.
  const ttsChoice = ref<boolean | null>(storedTts === null ? null : storedTts === '1')
  const autoTts = computed<boolean>({
    get: () =>
      ttsChoice.value ?? Boolean(configState.isTtsEnabled && audioService.autoSpeechEnabled.value),
    set: (on) => {
      ttsChoice.value = on
      write('auto_tts', on ? '1' : '0')
      if (on) audioService.unlock()
      else audioService.stop()
    },
  })
  const dice = ref<string[]>((read('dice') ?? '').split(',').filter(Boolean))
  watch(dice, (ids) => write('dice', ids.join(',')))
  const storedStyle = read('arena_style')
  const arenaStyle = ref<SkinId>(isSkinId(storedStyle) ? storedStyle : 'classic')
  watch(arenaStyle, (id) => write('arena_style', id))
  const arenaId = ref(read('arena_id') ?? '')
  watch(arenaId, (id) => write('arena_id', id))
  return {
    fast: storedSwitch('fast'),
    autoTts,
    fighterRemarks: storedSwitch('fighter_remarks'),
    inCharacter: storedSwitch('in_character'),
    fighterTts: storedSwitch('fighter_tts', true),
    dice,
    arenaStyle,
    arenaId,
  }
}
