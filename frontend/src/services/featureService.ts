/**
 * Feature module switches: the module overview of one adventure (saving goes through the
 * adventure update, field `features`).
 */
import { API_BASE, authHeaders } from '@/services/http'

export interface FeatureModuleStatus {
  id: string
  label: string
  description: string
  state: 'auto' | 'on' | 'off'
  has_content: boolean
  enabled: boolean
}

export const featureService = {
  async getFeatureOverview(adventureId: string): Promise<FeatureModuleStatus[]> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/features`, {
      headers: authHeaders(),
    })
    if (!res.ok) {
      const data = await res.json().catch(() => ({}))
      throw new Error(data.detail || 'Failed to load the feature modules')
    }
    const payload = await res.json()
    return payload.modules as FeatureModuleStatus[]
  },
}

export interface TokenEstimateBlock {
  key: string
  label: string
  pass: 'pass1' | 'pass2'
  tokens: number
}

export type TokenEstimate =
  | { available: false; reason: string }
  | {
      available: true
      session_id: string
      method: string
      pass_totals: { pass1: number; pass2: number; total: number }
      blocks: TokenEstimateBlock[]
    }

export async function estimateFeatureTokens(
  adventureId: string,
  features: Record<string, string> | null,
): Promise<TokenEstimate> {
  const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/features/estimate`, {
    method: 'POST',
    headers: authHeaders(true),
    body: JSON.stringify({ features }),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail || 'Failed to estimate the token budget')
  }
  return (await res.json()) as TokenEstimate
}
