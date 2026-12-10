/**
 * Listen into one track on the "My music" page. Only one preview plays at a time; it stops
 * when the page unmounts. Errors (404, a host the browser blocks) are reported, not thrown.
 */
import { onBeforeUnmount, ref, type Ref } from 'vue'

export interface TrackPreview {
  playingUrl: Ref<string>
  error: Ref<string>
  toggle: (url: string) => void
  stop: () => void
}

export function useTrackPreview(): TrackPreview {
  const playingUrl = ref('')
  const error = ref('')
  let audio: HTMLAudioElement | null = null

  function stop(): void {
    audio?.pause()
    if (audio) audio.src = ''
    audio = null
    playingUrl.value = ''
  }

  function toggle(url: string): void {
    const same = playingUrl.value === url
    stop()
    if (same || !url) return
    error.value = ''
    audio = new Audio(url)
    audio.volume = 0.8
    audio.addEventListener('ended', stop)
    audio.addEventListener('error', () => {
      error.value = 'The track could not be played. Check the URL and that the server allows playback from here.'
      stop()
    })
    playingUrl.value = url
    audio.play().catch(() => {
      error.value = 'The browser refused to play the track.'
      stop()
    })
  }

  onBeforeUnmount(stop)
  return { playingUrl, error, toggle, stop }
}
