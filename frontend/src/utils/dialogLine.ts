import type { ChatMessage, PendingDialog } from '@/types'

/**
 * The spoken side of a script's choice dialog.
 *
 * With a speaker, the question is a speech panel in the story feed and the options follow below
 * it. The server saves the line only once the player answered, so until then the feed shows this
 * client-side message at its end.
 */

/** Prefix of the player messages that record a dialog choice (backend: CHOICE_MESSAGE_PREFIX). */
const CHOICE_PREFIX = '[Choice]'
const LINE_KEY_PREFIX = 'dialog-line-'

export function dialogLineMessage(
  dialog: PendingDialog | null,
  place: { sceneId: string | null; sequenceId: string | null },
): ChatMessage | null {
  if (!dialog?.line) return null
  return {
    _key: `${LINE_KEY_PREFIX}${dialog.id}`,
    role: 'assistant',
    content: dialog.line,
    timestamp: new Date(),
    scene_id: place.sceneId,
    sequence_id: place.sequenceId,
  }
}

/** The option as the protagonist says it: no notes in brackets ("[250 gold]"), code or outer quotes. */
export function choiceSpeech(label: string): string {
  return String(label || '')
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/\[[^\]\n]*\]/g, ' ')
    .replace(/[`*]+/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^["“„»]([^"“”„«»]*)["”“«]$/, '$1')
    .trim()
}

/** What the protagonist said, for a saved answer to a speaker (`[Choice] "..."`); else null. */
export function spokenChoice(content: string): string | null {
  const text = content.trim()
  if (!text.startsWith(`${CHOICE_PREFIX} "`)) return null
  return choiceSpeech(text.slice(CHOICE_PREFIX.length)) || null
}

/**
 * The option the Play-Agent just picked for a speaker's line: the newest message is its choice,
 * right behind the line it answers. Saved messages (with an id) are history, not a new choice.
 */
export function liveChoiceLabel(messages: ChatMessage[]): string | null {
  const choice = messages[messages.length - 1]
  const line = messages[messages.length - 2]
  if (!choice || choice.id || choice.role !== 'user' || !choice.content.startsWith(CHOICE_PREFIX)) return null
  if (!line?._key?.startsWith(LINE_KEY_PREFIX)) return null
  return choice.content.slice(CHOICE_PREFIX.length).trim()
}
