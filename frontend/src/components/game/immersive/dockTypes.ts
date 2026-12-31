import type { Component } from 'vue'

export interface DockItem {
  id: string
  label: string
  title: string
  icon: Component
  /** Card artwork; without it the card shows the icon large (e.g. Debug). */
  art?: string
  /** The artwork is a character portrait: keep the head in view when cropping. */
  portrait?: boolean
  /** Signature hue of the card, blended with the theme's ink and gilded frame. */
  tint: string
  badge?: number
  glow?: boolean
  dot?: boolean
  action: () => void
}

/** Cards that stay in the bottom bar on phones and upright tablets; the others move into the More menu. */
const SHORT_DOCK_IDS = ['quests', 'map', 'hero', 'log']

export function splitDockItems(items: DockItem[], isShort: boolean): { bar: DockItem[]; more: DockItem[] } {
  if (!isShort) return { bar: items, more: [] }
  return {
    bar: items.filter((item) => SHORT_DOCK_IDS.includes(item.id)),
    more: items.filter((item) => !SHORT_DOCK_IDS.includes(item.id)),
  }
}
