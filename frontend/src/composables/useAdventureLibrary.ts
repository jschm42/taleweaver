import { computed, ref, type ComputedRef, type Ref } from 'vue'
import { adventureLibraryService } from '@/services/adventureLibrary'
import type { AdventureCatalogResponse, AdventureLibraryItem } from '@/types/adventureLibrary'
import { useLibrarySources, type UseLibrarySourcesResult } from '@/composables/useLibrarySources'

/** What the locked dialog is busy with; `null` while it is idle. */
export interface AdventureInstallStatus {
  phase: 'installing' | 'refreshing'
  title: string
  current: number
  total: number
}

export interface UseAdventureLibraryOptions {
  /** Runs after the last install, while the dialog is still locked (e.g. reload the portal). */
  onInstalled?: () => Promise<void>
}

export interface UseAdventureLibraryResult {
  isOpen: Ref<boolean>
  /** The library sources and the one the catalog shows. */
  librarySources: UseLibrarySourcesResult
  /** Optional `name` / `description` of the shown source's `library.json`. */
  libraryName: Ref<string>
  libraryDescription: Ref<string>
  items: Ref<AdventureLibraryItem[]>
  /** `items` minus deprecated entries unless `showDeprecated` is on; what the dialog lists. */
  visibleItems: ComputedRef<AdventureLibraryItem[]>
  showDeprecated: Ref<boolean>
  deprecatedCount: ComputedRef<number>
  loading: Ref<boolean>
  error: Ref<string | null>
  staleCatalog: Ref<boolean>
  /** How many catalog entries the server's age rating policy hid, and that limit. */
  ratingHiddenCount: Ref<number>
  maxAgeRating: Ref<number | null>
  selectedIds: Ref<Set<string>>
  selectedCount: ComputedRef<number>
  selectedTotalBytes: ComputedRef<number>
  catalogTotalBytes: ComputedRef<number>
  allSelectableSelected: ComputedRef<boolean>
  installErrors: Ref<string[]>
  installingId: Ref<string | null>
  installStatus: Ref<AdventureInstallStatus | null>
  isSubmitting: Ref<boolean>
  openDialog: () => Promise<void>
  closeDialog: () => void
  load: () => Promise<void>
  refresh: () => Promise<void>
  isSelectable: (item: AdventureLibraryItem) => boolean
  isSelected: (id: string) => boolean
  toggle: (id: string) => void
  selectAll: () => void
  clearSelection: () => void
  setShowDeprecated: (show: boolean) => void
  downloadSelected: () => Promise<void>
  /** Shows another source's catalog; ignored while installing. */
  changeSource: (id: string) => Promise<void>
}

const SHOW_DEPRECATED_KEY = 'tw.adventureLibrary.showDeprecated'

/** The author's "Show deprecated" choice of this browser session; shown when nothing is stored. */
function readShowDeprecated(): boolean {
  try {
    return sessionStorage.getItem(SHOW_DEPRECATED_KEY) !== 'false'
  } catch {
    return true
  }
}

function writeShowDeprecated(show: boolean): void {
  try {
    sessionStorage.setItem(SHOW_DEPRECATED_KEY, String(show))
  } catch {
    // Storage blocked (private mode, disabled site data): the choice lasts until reload.
  }
}

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback
}

/** Owns the adventure library dialog: catalog, selection and sequential installs. */
export function useAdventureLibrary(options: UseAdventureLibraryOptions = {}): UseAdventureLibraryResult {
  const isOpen = ref(false)
  const librarySources = useLibrarySources(
    adventureLibraryService.fetchSources,
    'tw.adventureLibrary.source',
  )
  const { selectedSourceId } = librarySources
  const libraryName = ref('')
  const libraryDescription = ref('')
  const items = ref<AdventureLibraryItem[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  const staleCatalog = ref(false)
  const ratingHiddenCount = ref(0)
  const maxAgeRating = ref<number | null>(null)
  const selectedIds = ref<Set<string>>(new Set())
  const isSubmitting = ref(false)
  const installingId = ref<string | null>(null)
  const installErrors = ref<string[]>([])
  const installStatus = ref<AdventureInstallStatus | null>(null)
  // Deprecated adventures are listed by default; hiding them is remembered for the browser session.
  const showDeprecated = ref(readShowDeprecated())

  // Current adventures always come first; each group keeps the catalog order.
  const visibleItems = computed(() => {
    const current = items.value.filter((item) => !item.entry.deprecated)
    const deprecated = items.value.filter((item) => item.entry.deprecated)
    return showDeprecated.value ? [...current, ...deprecated] : current
  })
  const deprecatedCount = computed(() => items.value.filter((item) => item.entry.deprecated).length)
  // Hidden entries never count as selected, so they are never installed unseen.
  const selectedItems = computed(() => visibleItems.value.filter((item) => selectedIds.value.has(item.entry.id)))
  const selectedCount = computed(() => selectedItems.value.length)
  const selectedTotalBytes = computed(() => selectedItems.value.reduce((sum, item) => sum + item.entry.size_bytes, 0))
  const catalogTotalBytes = computed(() => visibleItems.value.reduce((sum, item) => sum + item.entry.size_bytes, 0))
  const selectableItems = computed(() => visibleItems.value.filter(isSelectable))
  const allSelectableSelected = computed(
    () => selectableItems.value.length > 0 && selectableItems.value.every((item) => selectedIds.value.has(item.entry.id)),
  )

  /** Single selection rule, shared by `selectAll()` and the card checkboxes. */
  function isSelectable(item: AdventureLibraryItem): boolean {
    return !isSubmitting.value && item.installed_version !== item.entry.version
  }

  function isSelected(id: string): boolean {
    return selectedIds.value.has(id)
  }

  function toggle(id: string) {
    const item = items.value.find((candidate) => candidate.entry.id === id)
    const next = new Set(selectedIds.value)
    if (next.has(id)) {
      next.delete(id)
    } else if (item && isSelectable(item)) {
      next.add(id)
    }
    selectedIds.value = next
  }

  function selectAll() {
    selectedIds.value = new Set(selectableItems.value.map((item) => item.entry.id))
  }

  function clearSelection() {
    selectedIds.value = new Set()
  }

  /** Toggles the deprecated filter; hiding entries also drops them from the selection. */
  function setShowDeprecated(show: boolean) {
    showDeprecated.value = show
    writeShowDeprecated(show)
    pruneSelection()
  }

  /** Drop selections that are no longer selectable (installed meanwhile, removed, hidden). */
  function pruneSelection() {
    const selectable = new Set(selectableItems.value.map((item) => item.entry.id))
    selectedIds.value = new Set([...selectedIds.value].filter((id) => selectable.has(id)))
  }

  function applyCatalog(response: AdventureCatalogResponse) {
    items.value = response.items
    staleCatalog.value = response.stale
    libraryName.value = response.library_name ?? ''
    libraryDescription.value = response.library_description ?? ''
    ratingHiddenCount.value = response.rating_hidden_count ?? 0
    maxAgeRating.value = response.max_age_rating ?? null
    pruneSelection()
  }

  async function fetchInto(fetcher: () => Promise<AdventureCatalogResponse>, fallback: string) {
    loading.value = true
    try {
      applyCatalog(await fetcher())
    } catch (err) {
      error.value = errorMessage(err, fallback)
    } finally {
      loading.value = false
    }
  }

  function load(): Promise<void> {
    const sourceId = selectedSourceId.value
    return fetchInto(() => adventureLibraryService.fetchCatalog(sourceId), 'Failed to load the adventure catalog.')
  }

  function refresh(): Promise<void> {
    error.value = null
    const sourceId = selectedSourceId.value
    return fetchInto(
      () => adventureLibraryService.refreshCatalog(sourceId),
      'Failed to refresh the adventure catalog.',
    )
  }

  /** Drops the shown catalog, so entries of one source are never installed from another. */
  function resetCatalog(): void {
    items.value = []
    libraryName.value = ''
    libraryDescription.value = ''
    staleCatalog.value = false
    ratingHiddenCount.value = 0
    maxAgeRating.value = null
    clearSelection()
  }

  async function changeSource(id: string): Promise<void> {
    if (isSubmitting.value || !librarySources.selectSource(id)) {
      return
    }
    error.value = null
    resetCatalog()
    await load()
  }



  /** Installs one adventure; returns false and records the message when it fails. */
  async function installOne(item: AdventureLibraryItem): Promise<boolean> {
    try {
      await adventureLibraryService.install(item.entry.id, selectedSourceId.value)
      return true
    } catch (err) {
      installErrors.value = [...installErrors.value, `${item.entry.title}: ${errorMessage(err, 'Install failed.')}`]
      return false
    }
  }

  /** Lets the caller catch up (e.g. reload the portal) before the dialog unlocks. */
  async function notifyInstalled() {
    if (!options.onInstalled) {
      return
    }
    installStatus.value = { phase: 'refreshing', title: '', current: 0, total: 0 }
    try {
      await options.onInstalled()
    } catch (err) {
      console.error('[AdventureLibrary] Refresh after install failed', err)
    }
  }

  /**
   * Installs the selection one adventure at a time; a failure does not stop the rest.
   * The dialog stays locked until the imports are visible: in the catalog view and,
   * through `onInstalled`, wherever the caller lists adventures.
   */
  async function downloadSelected() {
    const queue = selectedItems.value.filter(isSelectable)
    if (queue.length === 0 || isSubmitting.value) {
      return
    }
    error.value = null
    installErrors.value = []
    isSubmitting.value = true
    try {
      let installed = 0
      for (const [index, item] of queue.entries()) {
        installingId.value = item.entry.id
        installStatus.value = { phase: 'installing', title: item.entry.title, current: index + 1, total: queue.length }
        installed += (await installOne(item)) ? 1 : 0
      }
      installingId.value = null
      clearSelection()
      if (installed > 0) {
        await notifyInstalled()
      }
      // Reload so `installed_version` reflects the imports.
      await load()
    } finally {
      installingId.value = null
      installStatus.value = null
      isSubmitting.value = false
    }
  }

  async function openDialog() {
    isOpen.value = true
    error.value = null
    await librarySources.loadSources()
    await load()
  }

  /** Closes the dialog; ignored while an install is running (the dialog is locked). */
  function closeDialog() {
    if (isSubmitting.value) {
      return
    }
    isOpen.value = false
  }

  return {
    isOpen,
    librarySources,
    libraryName,
    libraryDescription,
    items,
    visibleItems,
    showDeprecated,
    deprecatedCount,
    loading,
    error,
    staleCatalog,
    ratingHiddenCount,
    maxAgeRating,
    selectedIds,
    selectedCount,
    selectedTotalBytes,
    catalogTotalBytes,
    allSelectableSelected,
    installErrors,
    installingId,
    installStatus,
    isSubmitting,
    openDialog,
    closeDialog,
    load,
    refresh,
    isSelectable,
    isSelected,
    toggle,
    selectAll,
    clearSelection,
    setShowDeprecated,
    downloadSelected,
    changeSource,
  }
}
