import { audioService } from '@/services/audioService'
import type { DuelLogEntry } from '@/types/cards'

export interface DuelSpeaker {
  name: string
  /** Voice-list id; without one the narrator voice speaks. */
  voice?: string | null
}

/** The fighter card behind a `fighter_remark` event. */
export function remarkSpeaker(entry: DuelLogEntry): DuelSpeaker {
  return { name: String(entry.meta.name), voice: entry.meta.voice as string | null }
}

/** Speaks one line of a duel; `queued` lets the line before it finish first. */
export function speakDuelLine(line: string, speaker: DuelSpeaker, queued = false): void {
  const { name } = speaker
  const voice = speaker.voice || undefined
  audioService.unlock()
  void audioService.speak(line, {
    speaker: name,
    voiceOverride: voice,
    npcMetadata: voice ? { [name]: { name, voice } } : undefined,
    interruptCurrent: !queued,
  })
}
