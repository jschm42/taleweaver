import { reactive } from 'vue'
import { apiFetch } from '@/services/http'
import { authState } from '@/store/auth'
import { onboardingState } from '@/store/onboarding'
import { setupWizardState } from '@/store/setupWizard'

export interface WhatsNewEntry {
  id: string
  title: string
  version: string
  date: string
  body: string
}

interface WhatsNewResponse {
  entries: WhatsNewEntry[]
  latest_id: string | null
  last_seen_id: string | null
  has_unread: boolean
}

export const whatsNewState = reactive({
  entries: [] as WhatsNewEntry[],
  latestId: null as string | null,
  lastSeenId: null as string | null,
  hasUnread: false,
  isOpen: false,
  isLoaded: false,
  selectedId: null as string | null,
})

function otherStartupModalOpen(): boolean {
  return setupWizardState.isOpen || onboardingState.isOpen
}

export function isEntryUnread(entryId: string): boolean {
  if (!whatsNewState.hasUnread) return false
  if (!whatsNewState.lastSeenId) return true
  const seenIdx = whatsNewState.entries.findIndex((e) => e.id === whatsNewState.lastSeenId)
  const entryIdx = whatsNewState.entries.findIndex((e) => e.id === entryId)
  if (entryIdx === -1) return false
  return seenIdx === -1 || entryIdx < seenIdx
}

export async function loadWhatsNew(options: { autoOpen?: boolean } = {}): Promise<void> {
  if (!authState.isAuthenticated || whatsNewState.isLoaded) return
  try {
    const res = await apiFetch('/whats-new')
    if (!res.ok) return
    const data = (await res.json()) as WhatsNewResponse
    whatsNewState.entries = (data.entries || []).slice(0, 5)
    whatsNewState.latestId = data.latest_id ?? whatsNewState.entries[0]?.id ?? null
    whatsNewState.lastSeenId = data.last_seen_id ?? null
    whatsNewState.hasUnread = Boolean(data.has_unread)
    whatsNewState.selectedId = whatsNewState.latestId
    whatsNewState.isLoaded = true
    if (options.autoOpen && whatsNewState.hasUnread && !otherStartupModalOpen()) {
      whatsNewState.isOpen = true
    }
  } catch (error) {
    console.error('[WhatsNew] Failed to load changelog:', error)
  }
}

export function openWhatsNew(entryId?: string): void {
  if (entryId) {
    whatsNewState.selectedId = entryId
  } else if (!whatsNewState.selectedId) {
    whatsNewState.selectedId = whatsNewState.latestId
  }
  whatsNewState.isOpen = true
}

export function selectWhatsNewEntry(entryId: string): void {
  whatsNewState.selectedId = entryId
}

export async function markWhatsNewSeen(): Promise<void> {
  const targetId = whatsNewState.latestId
  if (!targetId) return
  whatsNewState.lastSeenId = targetId
  whatsNewState.hasUnread = false
  try {
    await apiFetch('/whats-new/seen', {
      method: 'PUT',
      includeJson: true,
      body: JSON.stringify({ last_seen_id: targetId }),
    })
  } catch (error) {
    console.error('[WhatsNew] Failed to persist read state:', error)
  }
}

export function closeWhatsNew(): void {
  whatsNewState.isOpen = false
  if (whatsNewState.hasUnread) {
    void markWhatsNewSeen()
  }
}

export function resetWhatsNew(): void {
  whatsNewState.entries = []
  whatsNewState.latestId = null
  whatsNewState.lastSeenId = null
  whatsNewState.hasUnread = false
  whatsNewState.isOpen = false
  whatsNewState.isLoaded = false
  whatsNewState.selectedId = null
}
