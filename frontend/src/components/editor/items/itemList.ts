/** Search, type and tag filters of the editor's Items page. */

export const MAX_ITEM_TAGS = 12
const TAG_PATTERN = /^[a-z0-9_-]{1,32}$/

export interface ListedItem {
  id: string
  name?: string | null
  item_type?: string | null
  tags?: string[] | null
  metadata_json?: { tags?: string[] | null } | null
}

const TYPE_LABELS: Record<string, string> = {
  DEFAULT: 'Default',
  CONSUMABLE: 'Consumable',
  WEARABLE: 'Wearable',
  WEAPON: 'Weapon',
  READABLE: 'Text log',
  CONTAINER: 'Container',
  SWITCH: 'Switch',
  CONTAINER_SWITCH: 'Container switch',
  CONSTRUCTABLE: 'Constructable',
  TIME_SKIP: 'Rest / time skip',
}

export function cleanItemTags(raw: unknown): string[] {
  const source = typeof raw === 'string' ? raw.split(',') : Array.isArray(raw) ? raw : []
  const result: string[] = []
  for (const entry of source) {
    const normalized = String(entry ?? '').trim().toLowerCase().replace(/\s+/g, '-')
    if (TAG_PATTERN.test(normalized) && !result.includes(normalized)) {
      result.push(normalized)
      if (result.length >= MAX_ITEM_TAGS) break
    }
  }
  return result
}

export function itemTagsOf(item: ListedItem | null | undefined): string[] {
  if (!item) return []
  const raw = Array.isArray(item.tags) && item.tags.length > 0 ? item.tags : item.metadata_json?.tags
  return cleanItemTags(raw)
}

export function collectItemTags(items: ListedItem[]): string[] {
  const seen = new Set<string>()
  for (const item of items) {
    for (const tag of itemTagsOf(item)) seen.add(tag)
  }
  return [...seen].sort((a, b) => a.localeCompare(b))
}

export function itemTypeOf(item: ListedItem): string {
  return String(item.item_type || 'DEFAULT').toUpperCase()
}

export function itemTypeLabel(type: string): string {
  return TYPE_LABELS[type] ?? type.charAt(0) + type.slice(1).toLowerCase().replace(/_/g, ' ')
}

/** Every word of the search must occur in the item's ID, name, type or tags. */
export function matchesItem(item: ListedItem, search: string, type: string, tag = ''): boolean {
  const itemType = itemTypeOf(item)
  if (type && itemType !== type) return false
  const tags = itemTagsOf(item)
  if (tag && !tags.includes(tag)) return false
  const text = `${item.id} ${item.name ?? ''} ${itemType} ${itemTypeLabel(itemType)} ${tags.join(' ')}`.toLowerCase()
  return search.toLowerCase().split(/\s+/).every((word) => text.includes(word))
}

/** The types that occur, with their counts, sorted by label. */
export function itemTypeOptions(items: ListedItem[]): { value: string; label: string }[] {
  const counts = new Map<string, number>()
  for (const item of items) counts.set(itemTypeOf(item), (counts.get(itemTypeOf(item)) ?? 0) + 1)
  const options = [...counts].map(([value, count]) => ({ value, label: `${itemTypeLabel(value)} (${count})` }))
  return [{ value: '', label: 'All types' }, ...options.sort((a, b) => a.label.localeCompare(b.label))]
}

/** The tags that occur across items, with their counts, sorted alphabetically. */
export function itemTagOptions(items: ListedItem[]): { value: string; label: string }[] {
  const counts = new Map<string, number>()
  for (const item of items) {
    for (const tag of itemTagsOf(item)) counts.set(tag, (counts.get(tag) ?? 0) + 1)
  }
  const options = [...counts].map(([value, count]) => ({ value, label: `#${value} (${count})` }))
  return [{ value: '', label: 'All tags' }, ...options.sort((a, b) => a.value.localeCompare(b.value))]
}
