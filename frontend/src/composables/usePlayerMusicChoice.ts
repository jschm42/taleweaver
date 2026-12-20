/**
 * The player's active music outside "My music": the portal profile and the in-game settings
 * pick a profile or a playlist and the mode (docs/specs/player_music.md). Saves at once and
 * tells a running game view to reload its playlists.
 */
import { computed, ref, type ComputedRef, type Ref } from 'vue'
import { playerMusicService } from '@/services/playerMusicService'
import { choiceValue, musicChoiceOptions, withChoice, type ChoiceOption } from '@/services/musicChoice'
import { PLAYER_MUSIC_CHANGED_EVENT, type MusicChoices, type MusicMode } from '@/types/playerMusic'

export const MUSIC_MODE_OPTIONS: { value: MusicMode; label: string }[] = [
  { value: 'fill', label: 'Fill the gaps (adventure music first)' },
  { value: 'own', label: 'My music first' },
  { value: 'adventure', label: 'Adventure music only' },
]

export interface PlayerMusicChoice {
  choices: Ref<MusicChoices | null>
  options: ComputedRef<ChoiceOption[]>
  current: ComputedRef<string>
  mode: ComputedRef<MusicMode>
  loading: Ref<boolean>
  saving: Ref<boolean>
  error: Ref<string>
  load: () => Promise<void>
  choose: (value: string) => Promise<boolean>
  setMode: (mode: MusicMode) => Promise<boolean>
}

export function usePlayerMusicChoice(): PlayerMusicChoice {
  const choices = ref<MusicChoices | null>(null)
  const loading = ref(false)
  const saving = ref(false)
  const error = ref('')

  const options = computed(() =>
    choices.value ? musicChoiceOptions(choices.value.profiles, choices.value.playlists) : [],
  )
  const current = computed(() => (choices.value ? choiceValue(choices.value.preferences) : ''))
  const mode = computed<MusicMode>(() => choices.value?.preferences.mode ?? 'fill')

  async function load(): Promise<void> {
    loading.value = true
    error.value = ''
    try {
      choices.value = await playerMusicService.choices()
    } catch (err) {
      error.value = err instanceof Error && err.message ? err.message : 'Failed to load your music.'
    } finally {
      loading.value = false
    }
  }

  async function save(next: MusicChoices['preferences']): Promise<boolean> {
    if (!choices.value) return false
    saving.value = true
    error.value = ''
    try {
      const saved = await playerMusicService.savePreferences(next)
      choices.value = { ...choices.value, preferences: saved }
      window.dispatchEvent(new CustomEvent(PLAYER_MUSIC_CHANGED_EVENT))
      return true
    } catch (err) {
      error.value = err instanceof Error && err.message ? err.message : 'Failed to save your music choice.'
      return false
    } finally {
      saving.value = false
    }
  }

  async function choose(value: string): Promise<boolean> {
    if (!choices.value) return false
    const next = withChoice(choices.value.preferences, value)
    // Picking music while "adventure only" is set would play nothing: switch to filling the gaps.
    if (value && next.mode === 'adventure') next.mode = 'fill'
    return save(next)
  }

  async function setMode(next: MusicMode): Promise<boolean> {
    if (!choices.value) return false
    return save({ ...choices.value.preferences, mode: next })
  }

  return { choices, options, current, mode, loading, saving, error, load, choose, setMode }
}
