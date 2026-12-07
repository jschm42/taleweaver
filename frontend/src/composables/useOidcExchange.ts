import { api } from '@/composables/useApi'
import { authState, refreshUser, setToken } from '@/store/auth'

const OIDC_CODE_QUERY = 'oidc_code'

/**
 * Shared in-flight exchange.
 *
 * The app-level auth check, the login view and the consent view all run around
 * the same navigation, so they must not redeem the one-time code twice. The
 * code is read from the address bar instead of the router query so every caller
 * observes the same value.
 */
let inflight: Promise<boolean> | null = null

function readCode(): string {
  if (typeof window === 'undefined') return ''
  return new URL(window.location.href).searchParams.get(OIDC_CODE_QUERY) || ''
}

function stripCodeFromUrl(): void {
  const url = new URL(window.location.href)
  url.searchParams.delete(OIDC_CODE_QUERY)
  window.history.replaceState({}, document.title, url.pathname + url.search + url.hash)
}

async function exchangeOidcCode(): Promise<boolean> {
  const code = readCode()
  if (!code) return false
  const res = await api.exchangeOidcCode(code)
  setToken(res.access_token, true)
  authState.isAuthenticated = true
  authState.isInitialized = true
  try {
    await refreshUser()
  } catch (err) {
    console.error('Failed to load profile after OIDC login:', err)
  }
  stripCodeFromUrl()
  return true
}

/**
 * Redeem a one-time OIDC login code delivered in the query string.
 *
 * The code is bound to this browser by an HttpOnly cookie set when the login
 * started. On success the token is stored, the profile is loaded, and the code
 * is stripped from the address bar so a reload cannot replay it.
 */
export function consumeOidcCode(): Promise<boolean> {
  inflight ??= exchangeOidcCode()
  return inflight
}

/** Turn an OIDC exchange failure into a message the login page can show. */
export function oidcExchangeErrorMessage(err: unknown): string {
  const status = (err as { status?: number } | null)?.status
  const message = (err as { message?: string } | null)?.message
  if (status === 403 && message) {
    // Provisioned SSO accounts stay inactive until an admin approves them.
    return message
  }
  return 'Single sign-on failed. Please try again.'
}