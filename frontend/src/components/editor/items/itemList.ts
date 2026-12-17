/**
 * Search, type filter and view settings of the editor's Items page. The view (tiles or table,
 * tile size) is kept in the browser; search and type survive a trip to an item and back.
 */
import { ref, watch, type Ref } from 'vue'

export type ItemView = 'tiles' | 'table'
export type TileSize = 'sm' | 'md' | 'lg'

export interface ListedItem {
  id: string
  name?: string | null
  item_type?: string | null
}

const VIEW_KEY = 'taleweaver_editor_items_view'
const VIEWS: ItemView[] = ['tiles', 'table']
const SIZES: TileSize[] = ['sm', 'md', 'lg']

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

function storedView(): { view: ItemView; size: TileSize } {
  try {
    const raw = JSON.parse(localStorage.getItem(VIEW_KEY) ?? '{}')
    return {
      view: VIEWS.includes(raw?.view) ? raw.view : 'tiles',
      size: SIZES.includes(raw?.size) ? raw.size : 'md',
    }
  } catch {
    return { view: 'tiles', size: 'md' }
  }
}

const lastSearch = new Map<string, { search: string; type: string; holder: string }>()

export interface ItemListState {
  search: Ref<string>
  type: Ref<string>
  /** Key of the holder whose items are shown (`itemHolders.ts`), empty for all. */
  holder: Ref<string>
  view: Ref<ItemView>
  size: Ref<TileSize>
}

export function useItemList(adventureId: string): ItemListState {
  const saved = lastSearch.get(adventureId)
  const search = ref(saved?.search ?? '')
  const type = ref(saved?.type ?? '')
  const holder = ref(saved?.holder ?? '')
  const stored = storedView()
  const view = ref<ItemView>(stored.view)
  const size = ref<TileSize>(stored.size)
  watch([search, type, holder], () => lastSearch.set(adventureId, { search: search.value, type: type.value, holder: holder.value }))
  watch([view, size], () => {
    try {
      localStorage.setItem(VIEW_KEY, JSON.stringify({ view: view.value, size: size.value }))
    } catch {
      // Storage blocked: the choice lasts until the page is left.
    }
  })
  return { search, type, holder, view, size }
}
