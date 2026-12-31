/** The assistant's conversation: message list, what goes back to the server, browser storage. */
import type { AssistantProposal } from '@/services/assistantService'

/** An applied proposal: what the undo needs, and what the validator found because of it. */
export interface AppliedChange {
  id: string | null
  findings: string[]
}

export interface AssistantMessage {
  id: string
  role: 'user' | 'assistant'
  text: string
  proposals?: AssistantProposal[]
  /** The applied proposals by position. */
  changes?: Record<number, AppliedChange>
  /** Picked from the editor's suggestions. */
  suggested?: boolean
  /** The request failed; the text explains why. */
  failed?: boolean
}

export interface Conversation {
  messages: AssistantMessage[]
  /** Summary of the messages before `summarized`. */
  summary: string
  summarized: number
}

export interface HistoryEntry {
  role: 'user' | 'assistant'
  text: string
}

const MAX_STORED_MESSAGES = 80
const MAX_HISTORY_ENTRIES = 40
const MAX_ENTRY_LENGTH = 12000
const MAX_PATCH_LENGTH = 5000

export function emptyConversation(): Conversation {
  return { messages: [], summary: '', summarized: 0 }
}

function proposalText(proposal: AssistantProposal, applied: boolean): string {
  const patches = JSON.stringify(
    proposal.patches.map((p) => ({ target: `${p.target_type}:${p.target_id ?? ''}`, field_updates: p.field_updates })),
  )
  const status = applied ? 'applied by the author' : 'not applied'
  return `[Proposal "${proposal.title}" (${status}): ${patches.slice(0, MAX_PATCH_LENGTH)}]`
}

/** One message as the model reads it later; proposals come along so they can be refined. */
export function historyText(message: AssistantMessage): string {
  const proposals = (message.proposals ?? []).map((p, i) => proposalText(p, Boolean(message.changes?.[i])))
  return [message.text, ...proposals].filter(Boolean).join('\n').slice(0, MAX_ENTRY_LENGTH)
}

/** Messages that go along with a question: not covered by the summary, without failed exchanges. */
export function historyMessages(conversation: Conversation): AssistantMessage[] {
  const open = conversation.messages.slice(conversation.summarized)
  return open
    .filter((message, index) => !message.failed && !(message.role === 'user' && open[index + 1]?.failed))
    .slice(-MAX_HISTORY_ENTRIES)
}

export function historyEntries(messages: AssistantMessage[]): HistoryEntry[] {
  return messages.map((message) => ({ role: message.role, text: historyText(message) }))
}

/** Estimated tokens of the conversation that goes along with the next message (chars / 4, as on the server). */
export function historyTokens(conversation: Conversation): number {
  const texts = historyEntries(historyMessages(conversation)).map((entry) => entry.text)
  return Math.ceil([conversation.summary, ...texts].join('').length / 4)
}

/** Takes over the server's summary, which covers the first `count` entries of `sent`. */
export function applySummary(
  conversation: Conversation,
  sent: AssistantMessage[],
  summary: string,
  count: number,
): void {
  if (count <= 0 || !sent[count - 1]) return
  const last = conversation.messages.findIndex((message) => message.id === sent[count - 1].id)
  if (last < 0) return
  conversation.summary = summary
  conversation.summarized = last + 1
}

/** Drops the oldest messages beyond the storage limit. */
export function trimmed(conversation: Conversation): Conversation {
  const extra = conversation.messages.length - MAX_STORED_MESSAGES
  if (extra <= 0) return conversation
  return {
    messages: conversation.messages.slice(extra),
    summary: conversation.summary,
    summarized: Math.max(conversation.summarized - extra, 0),
  }
}

const storageKey = (adventureId: string): string => `tw_editor_assistant_${adventureId}`

export function loadConversation(adventureId: string): Conversation {
  try {
    const stored = JSON.parse(localStorage.getItem(storageKey(adventureId)) || 'null') as Conversation | null
    if (!stored || !Array.isArray(stored.messages)) return emptyConversation()
    return { messages: stored.messages, summary: stored.summary || '', summarized: stored.summarized || 0 }
  } catch {
    return emptyConversation()
  }
}

export function storeConversation(adventureId: string, conversation: Conversation): void {
  try {
    if (conversation.messages.length === 0) localStorage.removeItem(storageKey(adventureId))
    else localStorage.setItem(storageKey(adventureId), JSON.stringify(trimmed(conversation)))
  } catch {
    // Storage full or blocked: the conversation lasts until the editor is closed.
  }
}
