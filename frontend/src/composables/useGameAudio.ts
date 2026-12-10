/**
 * useGameAudio — plays the script audio of a session (`tw.audio`, `audio` field of GET /chat).
 *
 * The server decides what should play; this composable only follows it: it cross-fades to a
 * new track once its file is rendered, keeps the previous track while the next one is still
 * generating, and fades out on `tw.audio.stop()`. Mute and volume belong to the player
 * (store/audioPreferences, also set in the in-game settings) and apply at once when changed.
 * With music switched off (profile or reduced effects, store/musicPolicy) nothing plays and the
 * audio toggle is hidden.
 *
 * Looping tracks are not looped by the audio element: shortly before the end a second copy
 * starts and the two cross-fade, because generated clips rarely have a seamless loop point.
 * Tracks that do not loop (the player's own playlists, usePlayerMusic) report their end or a
 * load error through `onTrackEnded`, so the playlist can move on.
 */
import { computed, onBeforeUnmount, ref, watch, type ComputedRef, type Ref } from 'vue'
import type { AudioSnapshot } from '@/types'
import { audioDuck, audioMuted, audioVolume, setAudioVolume } from '@/store/audioPreferences'
import { audioService } from '@/services/audioService'
import { musicDisabled } from '@/store/musicPolicy'

const FADE_STEP_MS = 50
/** Cross-fade at the loop point; tracks shorter than three times this loop natively. */
const LOOP_OVERLAP_SECONDS = 1.5
const UNLOCK_EVENTS = ['pointerdown', 'keydown'] as const

interface Channel {
  audio: HTMLAudioElement
  url: string
  loop: boolean
  cancelled?: boolean
  /** True once the next loop copy took over (only one hand-off per channel). */
  handedOff?: boolean
  timer?: ReturnType<typeof setInterval>
  onTimeUpdate?: () => void
  onLoadedMetadata?: () => void
  onEnded?: () => void
  onError?: () => void
}

export interface GameAudioOptions {
  /** A track that does not loop finished (`ended`) or could not be loaded (`error`). */
  onTrackEnded?: (url: string, reason: 'ended' | 'error') => void
}

const activeChannels = new Set<Channel>()

function fade(channel: Channel, target: number, seconds: number, onDone?: () => void): void {
  if (channel.timer) clearInterval(channel.timer)
  const el = channel.audio
  const steps = Math.max(1, Math.round((seconds * 1000) / FADE_STEP_MS))
  const delta = (target - el.volume) / steps
  let left = steps
  channel.timer = setInterval(() => {
    left -= 1
    el.volume = left <= 0 ? target : Math.min(1, Math.max(0, el.volume + delta))
    if (left > 0) return
    clearInterval(channel.timer)
    channel.timer = undefined
    onDone?.()
  }, FADE_STEP_MS)
}

function release(channel: Channel): void {
  channel.cancelled = true
  if (channel.timer) {
    clearInterval(channel.timer)
    channel.timer = undefined
  }
  if (channel.onTimeUpdate) {
    channel.audio.removeEventListener('timeupdate', channel.onTimeUpdate)
    channel.onTimeUpdate = undefined
  }
  if (channel.onLoadedMetadata) {
    channel.audio.removeEventListener('loadedmetadata', channel.onLoadedMetadata)
    channel.onLoadedMetadata = undefined
  }
  if (channel.onEnded) channel.audio.removeEventListener('ended', channel.onEnded)
  if (channel.onError) channel.audio.removeEventListener('error', channel.onError)
  channel.onEnded = undefined
  channel.onError = undefined
  channel.audio.pause()
  channel.audio.src = ''
  activeChannels.delete(channel)
}

export interface GameAudioControls {
  muted: Ref<boolean>
  playerVolume: Ref<number>
  hasAudio: ComputedRef<boolean>
  isGenerating: ComputedRef<boolean>
  lastError: ComputedRef<string>
  /** True while a track plays (or fades in). */
  isPlaying: Ref<boolean>
  toggleMuted: () => void
  setVolume: (value: number) => void
  /** True after tw.audio.stop_speech() until the player's next action: no auto-speech. */
  speechHeld: Ref<boolean>
  /** Fade out the current track; it stays off until another track is due. */
  stopCurrent: () => void
  stopAll: () => void
}

export function useGameAudio(
  audio: Readonly<Ref<AudioSnapshot | null>>,
  options: GameAudioOptions = {},
): GameAudioControls {
  const muted = audioMuted
  const playerVolume = audioVolume
  // The player's mute, or music switched off entirely: nothing may be heard.
  const silenced = computed((): boolean => muted.value || musicDisabled.value)
  let current: Channel | null = null
  // URL of the track the player stopped (cleared when another track is due).
  let stoppedUrl = ''
  // Monotonic sequence & pending URL to prevent overlapping fadeOutCurrent callbacks from opening duplicate channels.
  let followSeq = 0
  let pendingUrl = ''
  const isPlaying = ref(false)
  let unlockPending = false

  /** True when the session has audio (script, scene or theme); the toggle is shown only then. */
  const hasAudio = computed(() => !!audio.value && !musicDisabled.value)
  const isGenerating = computed(() => audio.value?.now?.status === 'pending')
  const lastError = computed(() => audio.value?.now?.error || '')

  // Player volume x script volume (tw.audio.set_volume) x this playback (tw.audio.play(volume=...))
  // x ducking (combat dialog open; not for the player's own combat playlist).
  const duck = (): number => (audio.value?.now?.duck === false ? 1 : audioDuck.value)
  const targetVolume = (): number =>
    silenced.value ? 0 : playerVolume.value * (audio.value?.volume ?? 1) * (audio.value?.now?.volume ?? 1) * duck()

  function removeUnlock(): void {
    UNLOCK_EVENTS.forEach((evt) => window.removeEventListener(evt, retryPlayback))
    unlockPending = false
  }

  async function startChannel(channel: Channel, seconds: number): Promise<void> {
    try {
      await channel.audio.play()
      removeUnlock()
      if (channel.cancelled || channel !== current) {
        release(channel)
        return
      }
      fade(channel, targetVolume(), seconds)
    } catch {
      if (channel.cancelled || channel !== current) {
        release(channel)
        return
      }
      // Autoplay is blocked until the player interacts with the page.
      if (unlockPending) return
      unlockPending = true
      UNLOCK_EVENTS.forEach((evt) => window.addEventListener(evt, retryPlayback))
    }
  }

  function retryPlayback(): void {
    if (current && current.audio.paused && !silenced.value && !current.cancelled) startChannel(current, 1)
  }

  function fadeOutCurrent(seconds: number, onDone?: () => void): void {
    const old = current
    current = null
    isPlaying.value = false
    if (!old) {
      onDone?.()
      return
    }
    old.cancelled = true
    if (seconds <= 0) {
      release(old)
      onDone?.()
      return
    }
    fade(old, 0, seconds, () => {
      release(old)
      onDone?.()
    })
  }

  function handOffLoop(channel: Channel): void {
    const el = channel.audio
    const duration = el.duration
    if (channel !== current || channel.handedOff || !channel.loop || channel.cancelled) return
    if (!Number.isFinite(duration) || duration < LOOP_OVERLAP_SECONDS * 3) return
    if (duration - el.currentTime > LOOP_OVERLAP_SECONDS) return
    channel.handedOff = true
    const next = openChannel(channel.url, true)
    current = next
    isPlaying.value = true
    if (!silenced.value) startChannel(next, LOOP_OVERLAP_SECONDS)
    fade(channel, 0, LOOP_OVERLAP_SECONDS, () => release(channel))
  }

  function openChannel(url: string, loop: boolean): Channel {
    const audio = new Audio(url)
    audio.volume = 0
    const channel: Channel = { audio, url, loop }
    activeChannels.add(channel)
    const onLoadedMetadata = () => {
      // Short clips cannot overlap themselves; let the element loop them.
      audio.loop = loop && audio.duration < LOOP_OVERLAP_SECONDS * 3
    }
    const onTimeUpdate = () => handOffLoop(channel)
    const report = (reason: 'ended' | 'error') => () => {
      if (channel === current && !channel.cancelled && (reason === 'error' || !channel.loop)) {
        options.onTrackEnded?.(channel.url, reason)
      }
    }
    channel.onLoadedMetadata = onLoadedMetadata
    channel.onTimeUpdate = onTimeUpdate
    channel.onEnded = report('ended')
    channel.onError = report('error')
    audio.addEventListener('loadedmetadata', onLoadedMetadata)
    audio.addEventListener('timeupdate', onTimeUpdate)
    audio.addEventListener('ended', channel.onEnded)
    audio.addEventListener('error', channel.onError)
    return channel
  }

  function follow(snapshot: AudioSnapshot | null): void {
    const now = snapshot?.now ?? null
    if (!now) {
      followSeq += 1
      pendingUrl = ''
      stoppedUrl = ''
      fadeOutCurrent(0.5)
      return
    }
    // Still generating or failed: keep whatever plays now.
    if (now.status !== 'ready' || !now.url) return
    // The player stopped this track: stay silent until another one is due.
    if (now.url === stoppedUrl) return
    stoppedUrl = ''
    if (current?.url === now.url) {
      pendingUrl = ''
      current.loop = now.loop
      isPlaying.value = true
      if (!silenced.value) fade(current, targetVolume(), 0.5)
      return
    }
    if (pendingUrl === now.url) return
    // Switching scenes/tracks: fade out previous audio quickly and cleanly before starting new track
    const seq = ++followSeq
    const targetUrl = now.url
    const targetLoop = now.loop
    const targetFade = Math.min(now.fade, 1.5)
    pendingUrl = targetUrl
    fadeOutCurrent(0.3, () => {
      if (seq !== followSeq || audio.value?.now?.url !== targetUrl) return
      pendingUrl = ''
      if (current) release(current)
      current = openChannel(targetUrl, targetLoop)
      isPlaying.value = true
      if (!silenced.value) startChannel(current, targetFade)
    })
  }

  function stopCurrent(): void {
    followSeq += 1
    pendingUrl = ''
    stoppedUrl = current?.url || audio.value?.now?.url || ''
    fadeOutCurrent(0.5)
    for (const ch of Array.from(activeChannels)) {
      release(ch)
    }
    activeChannels.clear()
    isPlaying.value = false
  }

  function applyMuted(): void {
    if (!current) return
    if (silenced.value) {
      const channel = current
      fade(channel, 0, 0.8, () => channel.audio.pause())
      return
    }
    startChannel(current, 1)
  }

  function toggleMuted(): void {
    muted.value = !muted.value
  }

  function setVolume(value: number): void {
    setAudioVolume(value)
  }

  // Mute and volume may also change in the in-game settings.
  watch(silenced, applyMuted)
  watch(playerVolume, () => {
    if (current && !silenced.value && !current.timer) current.audio.volume = targetVolume()
  })
  // The combat dialog lowers the track under its sound effects and restores it afterwards.
  watch(audioDuck, () => {
    if (current && !silenced.value) fade(current, targetVolume(), 0.6)
  })

  // tw.audio.stop_speech(): the first snapshot only sets the baseline, so reloading the page
  // never replays an old stop request. Afterwards auto-speech is held until the player acts
  // again, so the script's own lines (narrate, NPC speech) are not read over the audio.
  let speechStopRev: number | null = null
  const speechHeld = ref(false)
  watch(
    () => audio.value?.speech_stop?.rev,
    (rev) => {
      if (rev === undefined) return
      const fresh = speechStopRev !== null && rev > speechStopRev
      speechStopRev = rev
      if (!fresh) return
      speechHeld.value = true
      void audioService.fadeOutAndStop(audio.value?.speech_stop?.fade ?? 0.5)
    },
    { immediate: true },
  )

  watch(
    () => [audio.value?.rev, audio.value?.now?.status, audio.value?.now?.url],
    () => follow(audio.value),
    { immediate: true },
  )

  function stopAll(): void {
    followSeq += 1
    pendingUrl = ''
    removeUnlock()
    for (const ch of Array.from(activeChannels)) {
      release(ch)
    }
    activeChannels.clear()
    current = null
    isPlaying.value = false
  }

  onBeforeUnmount(stopAll)

  return {
    muted,
    playerVolume,
    hasAudio,
    isGenerating,
    lastError,
    isPlaying,
    speechHeld,
    toggleMuted,
    setVolume,
    stopCurrent,
    stopAll,
  }
}
