/**
 * usePlayerMusic: lays the player's own playlists (`/api/music/active`) over the session audio,
 * like useCutscenePlayer lays a cut-scene track over it. The engine is not involved: the
 * situation (exploring or an open fight) comes from state the game view already has.
 * Spec: docs/specs/player_music.md.
 */
import { computed, onBeforeUnmount, onMounted, reactive, ref, type ComputedRef, type Ref } from 'vue'
import type { AudioSnapshot } from '@/types'
import { PLAYER_MUSIC_CHANGED_EVENT, type ActiveMusic, type MusicSituation } from '@/types/playerMusic'
import { playerMusicService } from '@/services/playerMusicService'
import { PlaylistCursor, playlistFor, shouldGiveUp } from '@/services/playerMusicQueue'
import { useToast } from '@/composables/useToast'

const PLAYER_FADE_SECONDS = 1.5

export interface PlayerMusic {
  effectiveAudio: ComputedRef<AudioSnapshot | null>
  /** Hand to useGameAudio's `onTrackEnded`: moves the playlist on. */
  trackEnded: (url: string, reason: 'ended' | 'error') => void
}

export function usePlayerMusic(audio: Readonly<Ref<AudioSnapshot | null>>, inCombat: Readonly<Ref<boolean>>): PlayerMusic {
  const toast = useToast()
  const active = ref<ActiveMusic | null>(null)
  const cursors = { explore: new PlaylistCursor(), combat: new PlaylistCursor() } satisfies Record<MusicSituation, PlaylistCursor>
  // Bumped when a cursor moves, so the computed below picks the next track.
  const position = reactive({ explore: 0, combat: 0 })
  const errorsInRow = { explore: 0, combat: 0 }
  // Situations whose playlist could not be loaded; cleared when the active music is reloaded.
  const gaveUp = reactive({ explore: false, combat: false })

  async function load(): Promise<void> {
    try {
      active.value = await playerMusicService.active()
      Object.assign(gaveUp, { explore: false, combat: false })
      Object.assign(errorsInRow, { explore: 0, combat: 0 })
    } catch {
      // Without the player's music the adventure's audio simply plays on.
      active.value = null
    }
  }

  // The in-game settings change the active music while the adventure runs.
  const reload = (): void => {
    void load()
  }
  onMounted(() => {
    void load()
    window.addEventListener(PLAYER_MUSIC_CHANGED_EVENT, reload)
  })
  onBeforeUnmount(() => window.removeEventListener(PLAYER_MUSIC_CHANGED_EVENT, reload))

  const choice = computed(() => {
    const playlist = playlistFor(active.value, audio.value, inCombat.value, gaveUp)
    if (!playlist) return null
    void position[playlist.situation]
    const track = cursors[playlist.situation].current(playlist.tracks, playlist.shuffle)
    return track ? { ...playlist, track } : null
  })

  const effectiveAudio = computed<AudioSnapshot | null>(() => {
    const base = audio.value
    const picked = choice.value
    if (!picked) return base
    return {
      enabled: base?.enabled ?? true,
      rev: base?.rev ?? 0,
      volume: 1,
      speech_stop: base?.speech_stop,
      now: {
        id: `player:${picked.track.id}`,
        name: picked.track.title,
        status: 'ready',
        url: picked.track.url,
        // A one-track playlist loops; longer ones move on when a track ends.
        loop: picked.tracks.length === 1,
        fade: PLAYER_FADE_SECONDS,
        source: 'player',
        duck: picked.situation !== 'combat',
      },
    }
  })

  function trackEnded(url: string, reason: 'ended' | 'error'): void {
    const picked = choice.value
    if (!picked || picked.track.url !== url) return
    errorsInRow[picked.situation] = reason === 'error' ? errorsInRow[picked.situation] + 1 : 0
    if (shouldGiveUp(errorsInRow[picked.situation], picked.tracks.length)) {
      gaveUp[picked.situation] = true
      const name = active.value?.situations[picked.situation]?.name ?? 'Your playlist'
      toast.warn(`"${name}" could not be loaded and is skipped. Check its tracks under "My music".`, 'Your music')
      return
    }
    cursors[picked.situation].advance(picked.shuffle)
    position[picked.situation] += 1
  }

  return { effectiveAudio, trackEnded }
}
