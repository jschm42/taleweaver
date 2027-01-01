import { api } from '@/composables/useApi'
import { API_BASE, authHeaders } from '@/services/http'

/** Shared game settings of the server (the clock format is a player preference on the user). */
export interface GameSettings {
  whisper_model?: string
}

export const gameViewService = {
  async fetchGameSettings(): Promise<GameSettings | null> {
    try {
      const settings = await api.getSettings({ includeAvailableConstants: false })

      // Sync TTS enabled state so in-game TTS controls (TextLogPanel etc.) show correctly
      const { configState } = await import('@/store/config')
      if ((settings as any)?.tts_settings !== undefined) {
        configState.isTtsEnabled = !!(settings as any).tts_settings?.enabled
      }

      if (settings?.game_settings) {
        return settings.game_settings as GameSettings
      }
      return null
    } catch (error) {
      console.error('Failed to fetch game settings', error)
      return null
    }
  },


  async fetchFullWorldDebug(gameId: string): Promise<any | null> {
    try {
      const res = await fetch(`${API_BASE}/adventures/${gameId}/session-debug`, {
        headers: authHeaders(false),
      })
      if (res.ok) {
        return await res.json()
      }
      // Fallback to chat endpoint with include_full_world
      const fallbackRes = await fetch(`${API_BASE}/adventures/${gameId}/chat?include_full_world=true`, {
        headers: authHeaders(false),
      })
      if (!fallbackRes.ok) return null
      const data = await fallbackRes.json()
      return data.full_world || null
    } catch {
      return null
    }
  },

  async resolveGameIdFromRouteId(routeId: string): Promise<string | null> {
    try {
      const sessions = await api.listSessions()
      const direct = sessions.find((s: any) => s.game_id === routeId)
      if (direct) return routeId

      const match = sessions.find((s: any) => s.template_id === routeId || s.adventure_id === routeId)
      return match?.game_id || null
    } catch (error) {
      console.error('Failed to resolve route id to game session id', error)
      return null
    }
  },

  async ensureGameIdForRouteId(routeId: string): Promise<string | null> {
    const resolved = await this.resolveGameIdFromRouteId(routeId)
    if (resolved) return resolved

    try {
      const created = await api.startSessionForTemplate(routeId)
      return created?.game_id || null
    } catch {
      return null
    }
  },
}
