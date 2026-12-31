import { API_BASE, authHeaders } from '@/services/http'
import type { FixProposal } from '@/services/adventureService'

export const ASSISTANT_MESSAGE_MAX = 4000

export type ContextLevel = 'page' | 'adventure'

export interface AssistantRequest {
  message: string
  history: { role: 'user' | 'assistant'; text: string }[]
  history_summary: string
  page: {
    page: string
    label: string
    target_type?: string
    target_id?: string
    values: Record<string, unknown>
  }
  context_level: ContextLevel
}

export interface AssistantReply {
  answer: string
  proposals: FixProposal[]
  history_summary: string
  summarized_messages: number
  error?: string | null
}

export interface AssistantApplyResult {
  status: 'applied' | 'no_op' | 'partial'
  applied_targets: string[]
  message?: string | null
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

  apply(adventureId: string, proposal: FixProposal): Promise<AssistantApplyResult> {
    return postJson(`${base(adventureId)}/apply`, { proposal }, 'The proposal could not be applied.')
  },
}
