import { computed, reactive, shallowRef, watch } from 'vue'
import { useGameAudio } from '@/composables/useGameAudio'
import { useToast } from '@/composables/useToast'
import { PlaylistCursor, shouldGiveUp } from '@/services/playerMusicQueue'
import type { AudioSnapshot } from '@/types'
import type { ArenaMusic, DuelArena } from '@/types/cardArenas'

const FADE_SECONDS = 1.5

/**
 * Plays the music of a duel's arena while the calling component is mounted. Mute, volume and the
 * profile's music switch apply as for all background music (useGameAudio).
 */
export function useArenaMusic(arena: () => DuelArena | null | undefined): void {
  const toast = useToast()
  // Taken over once per arena: every answer of the server carries the arena again, and a renewed
  // link of an uploaded track must not restart the music in the middle of a duel.
  const music = shallowRef<ArenaMusic | null>(null)
  const cursor = new PlaylistCursor()
  const state = reactive({ position: 0, errorsInRow: 0, gaveUp: false })

  watch(
    () => arena()?.id,
    () => {
      music.value = arena()?.music ?? null
      Object.assign(state, { errorsInRow: 0, gaveUp: false })
    },
    { immediate: true },
  )

  const track = computed(() => {
    void state.position
    if (!music.value || state.gaveUp) return null
    return cursor.current(music.value.tracks, music.value.shuffle)
  })

  const snapshot = computed<AudioSnapshot | null>(() => {
    if (!music.value || !track.value) return null
    return {
      enabled: true,
      rev: 0,
      volume: 1,
      now: {
        id: `arena:${track.value.id}`,
        name: track.value.title,
        status: 'ready',
        url: track.value.url,
        loop: music.value.tracks.length === 1,
        fade: FADE_SECONDS,
        source: 'player',
      },
    }
  })

  function onTrackEnded(url: string, reason: 'ended' | 'error'): void {
    if (!music.value || track.value?.url !== url) return
    state.errorsInRow = reason === 'error' ? state.errorsInRow + 1 : 0
    if (shouldGiveUp(state.errorsInRow, music.value.tracks.length)) {
      state.gaveUp = true
      toast.warn(`The arena music "${music.value.name}" could not be loaded.`)
      return
    }
    cursor.advance(music.value.shuffle)
    state.position += 1
  }

  useGameAudio(snapshot, { onTrackEnded })
}
