/**
 * Pure helpers for grouping identical inventory items into one tile with a count.
 * Every item stays its own entity with its own ID; grouping is strictly visual.
 */
import { itemResourceOf } from './itemResource'

export interface InventoryGroup<T = any> {
  key: string
  item: T
  items: T[]
  count: number
}

export function itemOriginId(item: any): string {
  if (!item || typeof item !== 'object') return ''
  return String(item.cloned_from || item.id || '').trim().toUpperCase()
}

export function itemGroupKey(item: any, index = 0): string {
  if (!item || typeof item !== 'object') return `__raw_${index}`
  if (item.equipped_slot) return `__equipped_${String(item.id || index)}`
  const origin = itemOriginId(item)
  if (!origin) return `__anon_${index}`

  const res = itemResourceOf(item)
  const resourceKey = res ? `${res.label}|${res.current}|${res.max}` : ''
  const switchState = String(item.switch_state || '').trim().toUpperCase()
  const itemType = String(item.item_type || '').trim().toUpperCase()
  const name = String(item.name || '').trim()
  const imageUrl = String(item.image_url || '').trim()
  const quest = item.quest_item ? '1' : '0'
  const locked = item.locked ? '1' : '0'
  const read = item.is_read ? '1' : '0'
  const companion = item.held_by_companion ? '1' : '0'

  return [origin, itemType, name, imageUrl, quest, locked, read, switchState, resourceKey, companion].join('::')
}

export function groupInventoryItems<T = any>(items: readonly T[]): InventoryGroup<T>[] {
  const groups: InventoryGroup<T>[] = []
  const byKey = new Map<string, InventoryGroup<T>>()

  for (let i = 0; i < (items || []).length; i++) {
    const item = items[i]
    const key = itemGroupKey(item, i)
    const existing = byKey.get(key)
    if (existing) {
      existing.items.push(item)
      existing.count = existing.items.length
      continue
    }
    const group: InventoryGroup<T> = {
      key,
      item,
      items: [item],
      count: 1,
    }
    byKey.set(key, group)
    groups.push(group)
  }

  return groups
}
