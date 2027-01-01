import { apiFetch, type ApiFetchInit } from '@/services/http'

export type HintLevel = 'brief' | 'detailed'

/** `GET /adventures/{id}/hint`: what Buzz can offer in the current chapter. */
export interface HintOffer {
  /** False when the chapter has no walkthrough to draw on. */
  available: boolean
  costs: Record<HintLevel, number>
  current_xp: number
  /** The last hint bought in this chapter; hearing it again is free. */
  last_hint: { level: HintLevel; text: string } | null
}

export interface BoughtHint {
  hint: string
  level: HintLevel
  cost: number
  current_xp: number
}

/** Writing a hint can take a slow model a while. */
const HINT_TIMEOUT_MS = 180_000

async function requestHint<T>(gameId: string, init: ApiFetchInit = {}): Promise<T> {
  const response = await apiFetch(`/adventures/${gameId}/hint`, { ...init, includeJson: true })
  const body = await response.json().catch(() => null)
  if (response.ok) return body as T
  throw new Error(typeof body?.detail === 'string' ? body.detail : 'Buzz could not think of a hint.')
}

export const hintService = {
  fetchOffer(gameId: string): Promise<HintOffer> {
    return requestHint(gameId)
  },

  buy(gameId: string, level: HintLevel, language: string | null): Promise<BoughtHint> {
    return requestHint(gameId, {
      method: 'POST',
      body: JSON.stringify({ level, language }),
      timeoutMs: HINT_TIMEOUT_MS,
    })
  },
}
