import { getImageUrl } from '@/utils/game_icons'

/** Class and style that lay an arena's background over the floor of its design (duelArena.css). */
export function arenaFloor(imageUrl: string | null | undefined): { class: string; style: Record<string, string> } {
  if (!imageUrl) return { class: 'tw-duel-floor', style: {} }
  // Previews of default arenas come inline; a cache version would break them.
  const url = imageUrl.startsWith('data:') ? imageUrl : getImageUrl(imageUrl)
  return {
    class: 'tw-duel-floor has-image',
    style: { '--duel-image': `url(${JSON.stringify(url)})` },
  }
}
