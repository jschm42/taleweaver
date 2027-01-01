/**
 * useBuzzHint — Buzz's visit: he flies in, asks which hint the player wants, tells it and leaves.
 *
 * The server writes the hint from the current chapter's walkthrough and charges the XP only when
 * it succeeded (`/{game_id}/hint`). With auto-speech on, Buzz reads the hint aloud and then
 * leaves by himself; without it he waits until the player sends him off.
 */
import { onBeforeUnmount, ref, type Ref } from 'vue'
import { audioService } from '@/services/audioService'
import { hintService, type HintLevel, type HintOffer } from '@/services/hintService'
import { isSpeechBusy } from '@/services/speechWait'
import { BUZZ_LINES, BUZZ_VOICE_ID, leaveDelay } from '@/utils/buzz'
import { hintText } from '@/utils/hintText'

export type BuzzPhase = 'hidden' | 'asking' | 'thinking' | 'telling'

interface UseBuzzHintOptions {
  gameId: () => string
  language: Ref<string | null | undefined>
  /** Why Buzz cannot come right now (turn running, fight), or null. */
  blockedReason: () => string | null
  /** Auto-speech reads characters aloud. */
  speaks: () => boolean
  speechContext: () => { adventureId?: string; sessionId?: string; title?: string }
  beforeOpen: () => void
  /** The XP was charged: reload sheet and awards. */
  onBought: () => Promise<unknown>
  notify: (message: string, type?: 'info' | 'success' | 'error') => void
}

export function useBuzzHint(options: UseBuzzHintOptions) {
  const phase = ref<BuzzPhase>('hidden')
  const offer = ref<HintOffer | null>(null)
  const line = ref('')
  const error = ref('')
  // Counts visits, so an answer or a finished speech of an earlier visit changes nothing.
  let visit = 0
  let speaking = false
  let leaveTimer: ReturnType<typeof setTimeout> | null = null

  function clearLeaveTimer(): void {
    if (leaveTimer) clearTimeout(leaveTimer)
    leaveTimer = null
  }

  async function speak(text: string): Promise<void> {
    speaking = true
    try {
      await audioService.enqueueSpeak(text, {
        ...options.speechContext(),
        voiceOverride: BUZZ_VOICE_ID,
        speaker: 'Buzz',
      })
    } finally {
      speaking = false
    }
  }

  function hush(): void {
    if (speaking) audioService.stop()
  }

  function close(): void {
    visit += 1
    clearLeaveTimer()
    hush()
    phase.value = 'hidden'
  }

  async function open(): Promise<void> {
    if (phase.value !== 'hidden') return
    const reason = options.blockedReason()
    if (reason) {
      options.notify(reason, 'info')
      return
    }
    const current = ++visit
    try {
      const loaded = await hintService.fetchOffer(options.gameId())
      if (current !== visit) return
      offer.value = loaded
    } catch {
      options.notify('Buzz cannot be reached right now.', 'error')
      return
    }
    options.beforeOpen()
    error.value = ''
    line.value = offer.value.available ? BUZZ_LINES.question : BUZZ_LINES.nothing
    phase.value = 'asking'
    // The narration being read goes first; Buzz then only asks in writing.
    if (options.speaks() && !isSpeechBusy()) void speak(line.value)
  }

  async function tell(text: string): Promise<void> {
    const current = visit
    line.value = hintText(text)
    phase.value = 'telling'
    if (!options.speaks()) return
    audioService.stop()
    const startedAt = Date.now()
    await speak(line.value)
    if (current !== visit || audioService.lastError.value) return
    leaveTimer = setTimeout(close, leaveDelay(line.value, Date.now() - startedAt))
  }

  async function choose(level: HintLevel): Promise<void> {
    if (phase.value !== 'asking') return
    const current = visit
    hush()
    error.value = ''
    phase.value = 'thinking'
    try {
      const bought = await hintService.buy(options.gameId(), level, options.language.value || null)
      void options.onBought()
      if (current !== visit) {
        options.notify('Buzz has your hint. Call him again to hear it for free.', 'info')
        return
      }
      await tell(bought.hint)
    } catch (err) {
      if (current !== visit) return
      error.value = err instanceof Error ? err.message : 'Buzz could not think of a hint.'
      phase.value = 'asking'
    }
  }

  function repeatLast(): void {
    const last = offer.value?.last_hint
    if (phase.value === 'asking' && last) void tell(last.text)
  }

  /** The player is still reading: Buzz stays until he is sent off. */
  function stay(): void {
    clearLeaveTimer()
  }

  onBeforeUnmount(close)

  return { phase, offer, line, error, open, close, choose, repeatLast, stay }
}
