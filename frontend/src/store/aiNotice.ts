import { reactive } from 'vue'

/**
 * The AI notice a player confirms before the first game opens (EU AI Act, Art. 50). Kept per
 * user and browser. Raise the version when the notice changes so much that it must be shown again.
 */
const STORAGE_PREFIX = 'taleweaver_ai_notice_v1'

const confirmed = reactive(new Set<string>())

function storageKey(userId: string): string {
  return `${STORAGE_PREFIX}:${userId}`
}

export function isAiNoticeConfirmed(userId: string): boolean {
  if (confirmed.has(userId)) return true
  try {
    return localStorage.getItem(storageKey(userId)) !== null
  } catch {
    // Without storage nothing is known about earlier visits: show the notice again.
    return false
  }
}

export function confirmAiNotice(userId: string): void {
  confirmed.add(userId)
  try {
    localStorage.setItem(storageKey(userId), new Date().toISOString())
  } catch {
    // Storage is unavailable (private mode): the confirmation counts for this visit.
  }
}
