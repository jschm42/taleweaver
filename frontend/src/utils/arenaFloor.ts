import { getImageUrl } from '@/utils/game_icons'

/** Class and style that lay an arena's background over the floor of its design (duelArena.css). */
export function arenaFloor(imageUrl: string | null | undefined): { class: string; style: Record<string, string> } {
  if (!imageUrl) return { class: 'tw-duel-floor', style: {} }
  return {
    class: 'tw-duel-floor has-image',
    style: { '--duel-image': `url(${JSON.stringify(getImageUrl(imageUrl))})` },
  }
}
