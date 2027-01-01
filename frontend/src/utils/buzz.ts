/** Buzz, the fairy who sells hints: his lines, his voice and how long he stays. */

/** Voice-list id ("Myrrdin", an old sonorous druid); other providers use the voice mapped to it. */
export const BUZZ_VOICE_ID = 'oR4uRy4fHDUGGISL0Rev'

export const BUZZ_LINES = {
  question: 'Stuck, my friend? Buzz knows the way! Would you like a little nudge, or shall I sing you the whole verse?',
  thinking: 'Hmm, let me pluck a string or two...',
  nothing: 'My harp is silent here. There is nothing I could tell you about this chapter.',
} as const

const LEAVE_PAUSE_MS = 3000
const READING_MS_PER_CHAR = 55

/** After reading a hint aloud Buzz leaves, but never before the text could be read silently. */
export function leaveDelay(text: string, spokenMs: number): number {
  return Math.max(LEAVE_PAUSE_MS, text.length * READING_MS_PER_CHAR - spokenMs)
}
