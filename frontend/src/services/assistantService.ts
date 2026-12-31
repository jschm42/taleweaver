import { API_BASE, authHeaders } from '@/services/http'
import type { FixProposal, FixProposalEntityPatch, ValidationFinding } from '@/services/adventureService'

export const ASSISTANT_MESSAGE_MAX = 4000

export type ContextLevel = 'page' | 'adventure'

/** Estimated prompt tokens per message for each context level, without the conversation. */
export type AssistantTokens = Record<ContextLevel, number>

export interface AssistantPageInfo {
  tokens: AssistantTokens
  /** Structural findings that concern the open page. */
  findings: ValidationFinding[]
}

export interface AssistantPagePayload {
  page: string
  label: string
  target_type?: string
  target_id?: string
  values: Record<string, unknown>
}

export interface AssistantRequest {
  message: string
  history: { role: 'user' | 'assistant'; text: string }[]
  history_summary: string
  page: AssistantPagePayload
  context_level: ContextLevel
  /** The message is one of the editor's suggestions, which are always English. */
  suggested: boolean
}

export interface AssistantPatch extends FixProposalEntityPatch {
  target_name?: string
  /** Stored value of every changed field. */
  previous?: Record<string, unknown>
  /** Deletions only: the places that name the element. */
  used_by?: string[]
}

export interface AssistantProposal extends FixProposal {
  patches: AssistantPatch[]
}

export interface AssistantReply {
  answer: string
  proposals: AssistantProposal[]
  history_summary: string
  summarized_messages: number
  error?: string | null
}

export interface AssistantApplyResult {
  status: 'applied' | 'no_op' | 'partial'
  applied_targets: string[]
  message?: string | null
  /** Names the change for the undo. */
  change_id?: string | null
  /** Structural findings the change introduced. */
  new_findings: ValidationFinding[]
}

export interface AssistantUndoResult {
  title: string
  new_findings: ValidationFinding[]
}

async function postJson<T>(url: string, body: unknown, fallbackError: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(url, { method: 'POST', headers: authHeaders(true), body: JSON.stringify(body), signal })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(typeof data.detail === 'string' ? data.detail : fallbackError)
  }
  return res.json()
}

const base = (adventureId: string): string =>
  `${API_BASE}/adventures/${encodeURIComponent(adventureId)}/editor/assistant`

export const assistantService = {
  ask(adventureId: string, request: AssistantRequest, signal?: AbortSignal): Promise<AssistantReply> {
    return postJson(base(adventureId), request, 'The assistant could not answer.', signal)
  },

  pageInfo(adventureId: string, page: AssistantPagePayload, signal?: AbortSignal): Promise<AssistantPageInfo> {
    return postJson(`${base(adventureId)}/page-info`, { page }, 'The page could not be checked.', signal)
  },

  apply(adventureId: string, proposal: AssistantProposal): Promise<AssistantApplyResult> {
    return postJson(`${base(adventureId)}/apply`, { proposal }, 'The proposal could not be applied.')
  },

  undo(adventureId: string, changeId: string): Promise<AssistantUndoResult> {
    return postJson(`${base(adventureId)}/changes/${encodeURIComponent(changeId)}/undo`, {}, 'The change could not be undone.')
  },
}
