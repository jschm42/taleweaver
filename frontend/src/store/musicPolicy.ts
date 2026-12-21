/**
 * Whether background music may play at all: the login theme, in-game audio tracks (scene,
 * script and cut-scene audio) and the library hover previews. Speech and combat sound effects
 * are not music and have their own switches (store/audioPreferences).
 *
 * Off when the player switched music off in the profile (`music_enabled`) or when the instance
 * runs with reduced effects (utils/reducedEffects). The profile value is mirrored to
 * localStorage so the login page, which has no user yet, honours it on this browser too.
 */
import { computed, watch } from 'vue'
import { authState } from '@/store/auth'
import { reducedEffects } from '@/utils/reducedEffects'

const STORED_KEY = 'profile_music_disabled'

function readStoredDisabled(): boolean {
  try {
    return localStorage.getItem(STORED_KEY) === '1'
  } catch {
    return false
  }
}

function writeStoredDisabled(value: boolean): void {
  try {
    localStorage.setItem(STORED_KEY, value ? '1' : '0')
  } catch {
    // Storage blocked: the login page just falls back to playing music.
  }
}

let storedDisabled = readStoredDisabled()

/** True when the signed-in player (or, signed out, the last player on this browser) turned music off. */
const profileMusicDisabled = computed((): boolean => {
  const user = authState.user
  if (!user) return storedDisabled
  return user.music_enabled === false
})

watch(
  () => authState.user?.music_enabled,
  (enabled) => {
    if (enabled === undefined) return
    storedDisabled = enabled === false
    writeStoredDisabled(storedDisabled)
  },
  { immediate: true },
)

/** True when no background music may play. */
export const musicDisabled = computed((): boolean => reducedEffects || profileMusicDisabled.value)
