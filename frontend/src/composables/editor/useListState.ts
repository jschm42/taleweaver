/**
 * Search, filters and view settings of an editor list page (Items, Characters, Scenes). View and tile
 * size are kept in the browser; search and filters survive a trip to an entry and back.
 */
import { reactive, ref, watch, type Ref } from 'vue'

export type ListView = 'tiles' | 'table'
export type TileSize = 'sm' | 'md' | 'lg'

export const VIEW_OPTIONS: { value: ListView; label: string }[] = [
  { value: 'tiles', label: 'Tiles' },
  { value: 'table', label: 'Table' },
]
export const SIZE_OPTIONS: { value: TileSize; label: string }[] = [
  { value: 'sm', label: 'Small' },
  { value: 'md', label: 'Medium' },
  { value: 'lg', label: 'Large' },
]

interface SavedSearch {
  search: string
  filters: Record<string, string>
}

const lastSearch = new Map<string, SavedSearch>()

const viewKey = (list: string): string => `taleweaver_editor_${list}_view`

function storedView(list: string): { view: ListView; size: TileSize } {
  try {
    const raw = JSON.parse(localStorage.getItem(viewKey(list)) ?? '{}')
    return {
      view: VIEW_OPTIONS.find((option) => option.value === raw?.view)?.value ?? 'tiles',
      size: SIZE_OPTIONS.find((option) => option.value === raw?.size)?.value ?? 'md',
    }
  } catch {
    return { view: 'tiles', size: 'md' }
  }
}

export interface ListState<K extends string> {
  search: Ref<string>
  /** Chosen value per filter; '' = no filter. */
  filters: Record<K, string>
  view: Ref<ListView>
  size: Ref<TileSize>
  clear: () => void
}

/** `list` names the page (storage key), `filterNames` its select filters. */
export function useListState<K extends string>(list: string, adventureId: string, filterNames: readonly K[]): ListState<K> {
  const memoryKey = `${list}:${adventureId}`
  const saved = lastSearch.get(memoryKey)
  const search = ref(saved?.search ?? '')
  const filters = reactive(Object.fromEntries(filterNames.map((name) => [name, saved?.filters[name] ?? '']))) as Record<K, string>
  const stored = storedView(list)
  const view = ref<ListView>(stored.view)
  const size = ref<TileSize>(stored.size)

  watch([search, filters], () => lastSearch.set(memoryKey, { search: search.value, filters: { ...filters } }))
  watch([view, size], () => {
    try {
      localStorage.setItem(viewKey(list), JSON.stringify({ view: view.value, size: size.value }))
    } catch {
      // Storage blocked: the choice lasts until the page is left.
    }
  })

  function clear(): void {
    search.value = ''
    for (const name of filterNames) filters[name] = ''
  }

  return { search, filters, view, size, clear }
}
