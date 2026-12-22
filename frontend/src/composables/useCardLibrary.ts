import { computed, ref } from 'vue'
import { useLibrarySources } from '@/composables/useLibrarySources'
import { cardLibraryService } from '@/services/cardLibraryService'
import { cardPackageService } from '@/services/cardPackageService'
import type {
  CardLibraryCatalog,
  LibraryPackage,
  LibraryPackageDetails,
  LibraryTarget,
} from '@/types/cardLibrary'
import type { ImportDecisions, ImportPlan, ImportResult } from '@/types/cardPackages'
import { initialDecisions } from '@/utils/cardPackages'

/** The last finished install; `playableDeckId` is set when a duel can start with it. */
export interface FinishedInstall {
  title: string
  result: ImportResult
  playableDeckId: string | null
}

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback
}

/**
 * State of the card library dialog: the catalog of one source, one opened package and one
 * install at a time. `onInstalled` runs after every change to the collection.
 */
export function useCardLibrary(onInstalled: (result: ImportResult) => void) {
  const librarySources = useLibrarySources(cardLibraryService.fetchSources, 'tw.cardLibrary.source')
  const { selectedSourceId, loadSources, selectSource } = librarySources

  const catalog = ref<CardLibraryCatalog | null>(null)
  const loading = ref(false)
  const error = ref('')
  const opened = ref<LibraryPackage | null>(null)
  const details = ref<LibraryPackageDetails | null>(null)
  const plan = ref<ImportPlan | null>(null)
  const planned = ref<LibraryPackage | null>(null)
  const decisions = ref<ImportDecisions>({ cards: {}, deck: null })
  const installingId = ref<string | null>(null)
  const finished = ref<FinishedInstall | null>(null)
  // Answers of an older request (another source or package) are dropped.
  let catalogRequest = 0
  let detailsRequest = 0

  const busy = computed(() => installingId.value !== null)

  async function loadCatalog(refresh = false): Promise<void> {
    const request = ++catalogRequest
    const source = selectedSourceId.value
    loading.value = true
    error.value = ''
    try {
      const loaded = refresh
        ? await cardLibraryService.refreshCatalog(source)
        : await cardLibraryService.fetchCatalog(source)
      if (request === catalogRequest) catalog.value = loaded
    } catch (err: unknown) {
      if (request === catalogRequest) error.value = errorMessage(err, 'The library could not be loaded.')
    } finally {
      if (request === catalogRequest) loading.value = false
    }
  }

  /** Loads the catalog; with a `target` its package opens at once. */
  async function start(target: LibraryTarget | null = null): Promise<void> {
    closePackage()
    closePlan()
    finished.value = null
    loading.value = true
    await loadSources()
    if (target) selectSource(target.source_id)
    if (catalog.value?.source_id !== selectedSourceId.value) catalog.value = null
    await loadCatalog()
    const wanted = catalog.value?.packages.find((item) => item.id === target?.package_id)
    if (wanted) await openPackage(wanted)
  }

  async function changeSource(id: string): Promise<void> {
    if (busy.value || !selectSource(id)) return
    catalog.value = null
    finished.value = null
    await loadCatalog()
  }

  async function openPackage(item: LibraryPackage): Promise<void> {
    const request = ++detailsRequest
    opened.value = item
    details.value = null
    error.value = ''
    try {
      const loaded = await cardLibraryService.fetchPackage(selectedSourceId.value, item.id)
      if (request === detailsRequest) details.value = loaded
    } catch (err: unknown) {
      if (request === detailsRequest) error.value = errorMessage(err, 'The package could not be loaded.')
    }
  }

  function closePackage(): void {
    detailsRequest += 1
    opened.value = null
    details.value = null
    error.value = ''
  }

  function closePlan(): void {
    plan.value = null
    planned.value = null
    error.value = ''
  }

  async function finish(item: LibraryPackage, result: ImportResult, playable: boolean): Promise<void> {
    finished.value = {
      title: item.title,
      result,
      playableDeckId: playable ? result.deck_id : null,
    }
    closePlan()
    closePackage()
    onInstalled(result)
    await loadCatalog()
  }

  async function install(item: LibraryPackage): Promise<void> {
    if (busy.value) return
    installingId.value = item.id
    error.value = ''
    finished.value = null
    try {
      const answer = await cardLibraryService.install(selectedSourceId.value, item.id)
      if (answer.plan) {
        decisions.value = initialDecisions(answer.plan)
        planned.value = item
        plan.value = answer.plan
      } else {
        // The server asks first when a deck is not playable.
        await finish(item, answer.result, true)
      }
    } catch (err: unknown) {
      error.value = errorMessage(err, 'The package could not be installed.')
    } finally {
      installingId.value = null
    }
  }

  async function confirmPlan(): Promise<void> {
    const current = plan.value
    const item = planned.value
    if (!current || !item || busy.value) return
    installingId.value = item.id
    error.value = ''
    try {
      const result = await cardPackageService.confirmImport(current.import_id, decisions.value)
      await finish(item, result, current.deck?.validation.valid ?? false)
    } catch (err: unknown) {
      error.value = errorMessage(err, 'The package could not be installed.')
    } finally {
      installingId.value = null
    }
  }

  return {
    ...librarySources,
    catalog,
    loading,
    error,
    opened,
    details,
    plan,
    planned,
    decisions,
    installingId,
    busy,
    finished,
    start,
    loadCatalog,
    changeSource,
    openPackage,
    closePackage,
    install,
    confirmPlan,
    closePlan,
  }
}
