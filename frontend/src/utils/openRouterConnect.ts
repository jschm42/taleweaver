/** Pure helpers of the OpenRouter sign-in: return address, remembered sign-in, model set texts. */
import type { ModelSet } from '@/services/openRouterService'

export type ConnectOrigin = 'wizard' | 'admin'

export interface PendingConnect {
  flow: string
  origin: ConnectOrigin
}

const STORAGE_KEY = 'openrouter_connect'
const CALLBACK_PATH = 'openrouter/callback'

const LOOPBACK = new Set(['localhost', '127.0.0.1'])
// Names that only exist in a home or company network, e.g. fritz.box of FRITZ!Box routers.
const PRIVATE_NAME = /\.(local|localdomain|lan|home|internal|intranet|corp|private|home\.arpa|fritz\.box)$/

/** A domain name from the internet: no IP address, no bare host name, no name of a local network. */
function isPublicName(hostname: string): boolean {
  const isIpAddress = hostname.includes(':') || /^[\d.]+$/.test(hostname)
  return !isIpAddress && hostname.includes('.') && !PRIVATE_NAME.test(hostname)
}

/**
 * Where OpenRouter sends the browser back to, or null when it cannot. It registers the address as
 * an app and refuses addresses of a home network, even with HTTPS ("Failed to create or update
 * app"). Returned to are loopback addresses on any port and public HTTPS sites; unusual ports of
 * those are not documented, so they use the pasted code too, which works everywhere.
 */
export function callbackUrlFor(
  location: { protocol: string; hostname: string; port: string; origin: string },
  basePath = '/',
): string | null {
  const isPublicSite = location.protocol === 'https:' && location.port === '' && isPublicName(location.hostname)
  if (!LOOPBACK.has(location.hostname) && !isPublicSite) return null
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
