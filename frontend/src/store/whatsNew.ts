import { computed, reactive } from 'vue'
import { WHATS_NEW } from '@/constants/whatsNew'

/** The "What's new" dialog: opens once per user and browser when there is an unread note. */
const STORAGE_PREFIX = 'taleweaver_whats_new_seen'

export const whatsNewState = reactive({
  isOpen: false,
  seenId: null as string | null,
})

const latestId = WHATS_NEW[0]?.id ?? ''

export const hasUnreadNews = computed((): boolean => latestId !== '' && whatsNewState.seenId !== latestId)

function storageKey(userId: string): string {
  return `${STORAGE_PREFIX}:${userId}`
}

export function loadWhatsNew(userId: string): void {
  try {
    whatsNewState.seenId = localStorage.getItem(storageKey(userId))
  } catch {
    // Without storage the dialog would open on every visit; keep it to the sidebar entry.
    whatsNewState.seenId = latestId
  }
}

export function markNewsSeen(userId: string): void {
  whatsNewState.seenId = latestId
  try {
    localStorage.setItem(storageKey(userId), latestId)
  } catch {
    // Storage is unavailable (private mode): the note counts as read for this visit.
  }
}
