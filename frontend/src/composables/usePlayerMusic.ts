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
import { MAX_CONSECUTIVE_ERRORS, PlaylistCursor, playlistFor } from '@/services/playerMusicQueue'

const PLAYER_FADE_SECONDS = 1.5

export interface PlayerMusic {
  effectiveAudio: ComputedRef<AudioSnapshot | null>
  /** Hand to useGameAudio's `onTrackEnded`: moves the playlist on. */
  trackEnded: (url: string, reason: 'ended' | 'error') => void
}

export function usePlayerMusic(audio: Readonly<Ref<AudioSnapshot | null>>, inCombat: Readonly<Ref<boolean>>): PlayerMusic {
  const active = ref<ActiveMusic | null>(null)
  const cursors = { explore: new PlaylistCursor(), combat: new PlaylistCursor() } satisfies Record<MusicSituation, PlaylistCursor>
  // Bumped when a cursor moves, so the computed below picks the next track.
  const position = reactive({ explore: 0, combat: 0 })
  let errorsInRow = 0
  const gaveUp = ref(false)

  async function load(): Promise<void> {
    try {
      active.value = await playerMusicService.active()
      gaveUp.value = false
      errorsInRow = 0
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
    if (gaveUp.value) return null
    const playlist = playlistFor(active.value, audio.value, inCombat.value)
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
    errorsInRow = reason === 'error' ? errorsInRow + 1 : 0
    if (errorsInRow >= MAX_CONSECUTIVE_ERRORS) {
      gaveUp.value = true
      return
    }
    cursors[picked.situation].advance(picked.shuffle)
    position[picked.situation] += 1
  }

  return { effectiveAudio, trackEnded }
}
