/** Pure helpers of the OpenRouter sign-in: return address, remembered sign-in, model set texts. */
import type { ModelSet } from '@/services/openRouterService'

export type ConnectOrigin = 'wizard' | 'admin'

export interface PendingConnect {
  flow: string
  origin: ConnectOrigin
}

const STORAGE_KEY = 'openrouter_connect'
const CALLBACK_PATH = 'openrouter/callback'

/**
 * Where OpenRouter sends the browser back to, or null when it cannot: it only returns to HTTPS
 * pages and to `localhost`. A server in the home network on plain HTTP uses a pasted code.
 */
export function callbackUrlFor(location: { protocol: string; hostname: string; origin: string }, basePath = '/'): string | null {
  const isLocalhost = location.protocol === 'http:' && location.hostname === 'localhost'
  if (location.protocol !== 'https:' && !isLocalhost) return null
  return `${location.origin}${basePath.endsWith('/') ? basePath : `${basePath}/`}${CALLBACK_PATH}`
}

/** localStorage, because creating an OpenRouter account may continue in another tab. */
export function rememberConnect(pending: PendingConnect): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(pending))
}

export function readConnect(): PendingConnect | null {
  try {
    const value = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null') as Partial<PendingConnect> | null
    if (typeof value?.flow !== 'string') return null
    return { flow: value.flow, origin: value.origin === 'admin' ? 'admin' : 'wizard' }
  } catch {
    return null
  }
}

export function forgetConnect(): void {
  localStorage.removeItem(STORAGE_KEY)
}

export function costLabel(set: ModelSet): string {
  if (set.cost_per_100_turns === null) return ''
  return `About $${set.cost_per_100_turns.toFixed(2)} per 100 turns, without images.`
}

interface ModelsInUse {
  small_model: string
  small_model_provider: string
  complex_model: string
  complex_model_provider: string
}

/** The set whose fast and story model are in use, or null. */
export function setInUse(sets: ModelSet[], settings: ModelsInUse): ModelSet | null {
  if (settings.small_model_provider !== 'openrouter' || settings.complex_model_provider !== 'openrouter') return null
  const modelOf = (set: ModelSet, role: string): string | undefined => set.models.find((entry) => entry.role === role)?.id
  return sets.find((set) =>
    modelOf(set, 'fast') === settings.small_model && modelOf(set, 'story') === settings.complex_model) ?? null
}
