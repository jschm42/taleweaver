import { reactive } from 'vue'
import { apiFetch } from '@/services/http'
import type { TtsPreferences } from '@/types/tts'

const ACCESS_TOKEN_KEY = 'access_token'

function loadAccessToken(): string | null {
  const sessionToken = sessionStorage.getItem(ACCESS_TOKEN_KEY)
  if (sessionToken) {
    return sessionToken
  }

  const persistentToken = localStorage.getItem(ACCESS_TOKEN_KEY)
  if (persistentToken) {
    return persistentToken
  }

  return null
}

export interface User {
  id: string
  username: string
  email?: string | null
  is_active?: boolean
  role: string
  profile_image_url?: string | null
  bio?: string | null
  default_language?: string | null
  earned_awards?: any[] | null
  game_log?: any[] | null
  adventure_count?: number
  total_xp?: number
  recovery_codes_remaining?: number
  /** False until the default adventures were loaded from the online library. */
  has_imported_defaults?: boolean
  tts_preferences?: Partial<TtsPreferences> | null
  /** Clock display in day-clock adventures; "adventure" keeps the adventure's own format. */
  clock_format?: ClockFormat
  /** False when the player switched background music off in the profile. */
  music_enabled?: boolean
  /** Copyright notice and license that new content starts with. */
  content_credits?: { copyright: string; license: string; license_url: string } | null
}

export type ClockFormat = 'adventure' | '24h' | '12h'

export const authState = reactive({
  user: null as User | null,
  token: loadAccessToken(),
  isAuthenticated: false,
  isInitialized: false
})

/** True when this browser keeps the sign-in after it is closed ("Remember Me"). */
export function isSignInRemembered(): boolean {
  return localStorage.getItem(ACCESS_TOKEN_KEY) !== null
}

/** Store the token in one place only, so a tab never restarts with an outdated copy. */
export function setToken(token: string, rememberMe: boolean = isSignInRemembered()) {
  authState.token = token
  const [target, other] = rememberMe ? [localStorage, sessionStorage] : [sessionStorage, localStorage]
  target.setItem(ACCESS_TOKEN_KEY, token)
  other.removeItem(ACCESS_TOKEN_KEY)
}

export function clearAuth() {
  localStorage.removeItem(ACCESS_TOKEN_KEY)
  clearTabAuth()
}

/** Sign out after the server rejected the token; a newer sign-in from another tab stays. */
export function clearRejectedAuth() {
  if (localStorage.getItem(ACCESS_TOKEN_KEY) === authState.token) {
    localStorage.removeItem(ACCESS_TOKEN_KEY)
  }
  clearTabAuth()
}

function clearTabAuth() {
  authState.user = null
  authState.token = null
  authState.isAuthenticated = false
  sessionStorage.removeItem(ACCESS_TOKEN_KEY)
}

export async function refreshUser() {
  if (!authState.token) return

  try {
    const res = await apiFetch('/auth/me', {
      method: 'GET',
      timeoutMs: 12000,
    })

    if (res.ok) {
      const userData = await res.json()
      authState.user = userData
      authState.isAuthenticated = true
    } else if (res.status === 401) {
      clearRejectedAuth()
    }
  } catch (error) {
    console.error('Failed to refresh user:', error)
  } finally {
    authState.isInitialized = true
  }
}

