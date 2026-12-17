/** Search and type filter of the editor's Items page. */

export interface ListedItem {
  id: string
  name?: string | null
  item_type?: string | null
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
}

export function itemTypeOf(item: ListedItem): string {
  return String(item.item_type || 'DEFAULT').toUpperCase()
}

export function itemTypeLabel(type: string): string {
  return TYPE_LABELS[type] ?? type.charAt(0) + type.slice(1).toLowerCase().replace(/_/g, ' ')
}

/** Every word of the search must occur in the item's ID, name or type. */
export function matchesItem(item: ListedItem, search: string, type: string): boolean {
  const itemType = itemTypeOf(item)
  if (type && itemType !== type) return false
  const text = `${item.id} ${item.name ?? ''} ${itemType} ${itemTypeLabel(itemType)}`.toLowerCase()
  return search.toLowerCase().split(/\s+/).every((word) => text.includes(word))
}

/** The types that occur, with their counts, sorted by label. */
export function itemTypeOptions(items: ListedItem[]): { value: string; label: string }[] {
  const counts = new Map<string, number>()
  for (const item of items) counts.set(itemTypeOf(item), (counts.get(itemTypeOf(item)) ?? 0) + 1)
  const options = [...counts].map(([value, count]) => ({ value, label: `${itemTypeLabel(value)} (${count})` }))
  return [{ value: '', label: 'All types' }, ...options.sort((a, b) => a.label.localeCompare(b.label))]
}
