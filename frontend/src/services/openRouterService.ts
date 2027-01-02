import { apiFetch, type ApiFetchInit } from '@/services/http'

export type ModelSetId = 'budget' | 'balanced' | 'premium'
export type ModelRole = 'fast' | 'story' | 'builder' | 'image_quick' | 'image_detailed'

export interface ModelSet {
  id: ModelSetId
  title: string
  description: string
  recommended: boolean
  /** Dollars for 100 narrated turns without caching; null when prices are unknown. */
  cost_per_100_turns: number | null
  models: { role: ModelRole; id: string; name: string }[]
}

export interface OpenRouterConnection {
  connected: boolean
  /** True when the account never bought credits; null when unknown. */
  needs_credits: boolean | null
}

export interface ConnectStart {
  auth_url: string
  flow: string
}

const TIMEOUT_MS = 40_000
export const OPENROUTER_CREDITS_URL = 'https://openrouter.ai/settings/credits'

async function request<T>(path: string, init: ApiFetchInit = {}): Promise<T> {
  const response = await apiFetch(`/settings/openrouter${path}`, { timeoutMs: TIMEOUT_MS, ...init, includeJson: true })
  const body = await response.json().catch(() => null)
  if (response.ok) return body as T
  throw new Error(typeof body?.detail === 'string' ? body.detail : 'The request to the server failed.')
}

const post = <T>(path: string, payload: unknown): Promise<T> =>
  request<T>(path, { method: 'POST', body: JSON.stringify(payload) })

export const openRouterService = {
  start: (callbackUrl: string | null): Promise<ConnectStart> => post('/connect/start', { callback_url: callbackUrl }),
  complete: (payload: { flow: string; code: string; state?: string }): Promise<OpenRouterConnection> =>
    post('/connect/complete', payload),
  status: (): Promise<OpenRouterConnection> => request('/status'),
  modelSets: (): Promise<ModelSet[]> => request('/model-sets'),
  applyModelSet: (setId: ModelSetId, includeImages: boolean): Promise<{ message: string }> =>
    post('/model-sets/apply', { set_id: setId, include_images: includeImages }),
}
