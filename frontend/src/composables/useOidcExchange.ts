import type { LocationQuery } from 'vue-router'
import { api } from '@/composables/useApi'
import { authState, setToken } from '@/store/auth'

const OIDC_CODE_QUERY = 'oidc_code'

/**
 * Redeem a one-time OIDC login code delivered in the query string.
 *
 * The code is bound to this browser by an HttpOnly cookie set when the login
 * started. On success the token is stored and the code is stripped from the
 * address bar so a reload cannot replay it.
 */
export async function consumeOidcCode(query: LocationQuery): Promise<boolean> {
  const raw = query[OIDC_CODE_QUERY]
  const code = typeof raw === 'string' ? raw : ''
  if (!code) return false
  const res = await api.exchangeOidcCode(code)
  setToken(res.access_token, true)
  authState.isAuthenticated = true
  authState.isInitialized = true
  const url = new URL(window.location.href)
  url.searchParams.delete(OIDC_CODE_QUERY)
  window.history.replaceState({}, document.title, url.pathname + url.search + url.hash)
  return true
}
