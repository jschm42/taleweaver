/**
 * The player's audio preferences, kept in localStorage per browser. Music and sound effects each
 * have their own switch and volume:
 * - `audio*`: background music and script audio (useGameAudio, the audio toggle, the in-game
 *   settings and the library hover preview),
 * - `sfx*`: sound effects of fights and Talewyrd duels (CombatSounds).
 *
 * Speech (TTS) always plays at full volume, so the default volume of 50% sits at about half the
 * loudness of the voices.
 */
import { ref, watch } from 'vue'

const VOLUME_KEY = 'game_audio_volume'
const MUTED_KEY = 'game_audio_muted'
const SFX_VOLUME_KEY = 'game_sfx_volume'
const SFX_MUTED_KEY = 'game_sfx_muted'
// Where a setting was kept before: music was renamed to audio, and sound effects shared its keys.
const FORMER_KEYS: Record<string, string> = {
  [VOLUME_KEY]: 'game_music_volume',
  [MUTED_KEY]: 'game_music_muted',
  [SFX_VOLUME_KEY]: VOLUME_KEY,
  [SFX_MUTED_KEY]: MUTED_KEY,
}
export const AUDIO_DEFAULT_VOLUME = 0.5

function readStored(key: string): string | null {
  try {
    for (let name: string | undefined = key; name; name = FORMER_KEYS[name]) {
      const value = localStorage.getItem(name)
      if (value !== null) return value
    }
  } catch {
    // Storage blocked: the defaults apply.
  }
  return null
}

function writeStored(key: string, value: string): void {
  try {
    localStorage.setItem(key, value)
  } catch {
    // Storage blocked: the choice lasts for this page view only.
  }
}

function clamp(value: number): number {
  return Number.isFinite(value) ? Math.min(1, Math.max(0, value)) : AUDIO_DEFAULT_VOLUME
}

function initialVolume(key: string): number {
  const stored = readStored(key)
  return stored === null ? AUDIO_DEFAULT_VOLUME : clamp(Number(stored))
}

/** Music volume 0..1, relative to speech (which plays at 1). */
export const audioVolume = ref(initialVolume(VOLUME_KEY))
export const audioMuted = ref(readStored(MUTED_KEY) === '1')
/** Volume 0..1 and switch of the sound effects, independent of the music. */
export const sfxVolume = ref(initialVolume(SFX_VOLUME_KEY))
export const sfxMuted = ref(readStored(SFX_MUTED_KEY) === '1')
/**
 * Temporary factor (0..1) on the background audio while something louder is on stage, e.g.
 * the combat dialog with its sound effects. Not stored; 1 = normal volume.
 */
export const audioDuck = ref(1)

watch(audioVolume, (value) => writeStored(VOLUME_KEY, String(clamp(value))))
watch(audioMuted, (value) => writeStored(MUTED_KEY, value ? '1' : '0'))
// Written at once: a value taken over from the music must not follow later music changes.
watch(sfxVolume, (value) => writeStored(SFX_VOLUME_KEY, String(clamp(value))), { immediate: true })
watch(sfxMuted, (value) => writeStored(SFX_MUTED_KEY, value ? '1' : '0'), { immediate: true })

export function setAudioVolume(value: number): void {
  audioVolume.value = clamp(value)
}

export function setSfxVolume(value: number): void {
  sfxVolume.value = clamp(value)
}
