import { SKIN_IDS, type SkinId } from '@/skins/skinRegistry'

const LAST_SKIN_KEY = 'tw.characterChat.lastSkin'

/** Return up to 2 uppercase initials for a character name (fallback when no portrait). */
export function characterInitials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean)
  if (words.length === 0) return '?'
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase()
  return `${words[0][0]}${words[1][0]}`.toUpperCase()
}

export function getSavedChatSkin(): SkinId {
  try {
    const raw = localStorage.getItem(LAST_SKIN_KEY)
    if (raw && (SKIN_IDS as readonly string[]).includes(raw)) {
      return raw as SkinId
    }
  } catch {
    // Ignore storage errors in non-browser test environments
  }
  return 'classic'
}

export function saveChatSkin(skin: SkinId): void {
  try {
    localStorage.setItem(LAST_SKIN_KEY, skin)
  } catch {
    // Ignore storage errors
  }
}
