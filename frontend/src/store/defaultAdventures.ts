import { api } from '@/composables/useApi'
import { authState } from '@/store/auth'

let running: { userId: string; done: Promise<boolean> } | null = null

async function install(userId: string): Promise<boolean> {
  try {
    const result = await api.importDefaults()
    // Without the online library the next visit tries again.
    if (result.status !== 'unavailable' && authState.user?.id === userId) {
      authState.user.has_imported_defaults = true
    }
    return result.status === 'success'
  } catch (error) {
    console.error('[DefaultAdventures] Loading failed:', error)
    return false
  } finally {
    running = null
  }
}

/**
 * Loads the default adventures from the online library after the first sign-in; true when
 * this added some. Callers at the same time share one request.
 */
export function ensureDefaultAdventures(): Promise<boolean> {
  const user = authState.user
  if (!user || user.has_imported_defaults !== false) {
    return Promise.resolve(false)
  }
  if (running?.userId !== user.id) {
    running = { userId: user.id, done: install(user.id) }
  }
  return running.done
}
