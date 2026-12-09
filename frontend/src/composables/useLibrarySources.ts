import { computed, ref, type ComputedRef, type Ref } from 'vue'
import { adventureLibraryService } from '@/services/adventureLibrary'
import type { LibrarySource, LibrarySourcesResponse, OwnLibrarySourceInput } from '@/types/adventureLibrary'
import { pickSourceId } from '@/utils/librarySources'

export { ownSourceLocalId } from '@/utils/librarySources'

export interface UseLibrarySourcesResult {
  sources: Ref<LibrarySource[]>
  /** Sources the player added; the only ones they may edit. */
  ownSources: ComputedRef<LibrarySource[]>
  defaultSourceId: Ref<string | null>
  allowUserSources: Ref<boolean>
  /** The source the catalog shows; empty = the server's default (before sources loaded). */
  selectedSourceId: Ref<string>
  selectedSource: ComputedRef<LibrarySource | null>
  sourcesError: Ref<string | null>
  isSavingSources: Ref<boolean>
  loadSources: () => Promise<void>
  selectSource: (id: string) => boolean
  saveOwnSources: (sources: OwnLibrarySourceInput[]) => Promise<boolean>
  clearSourcesError: () => void
}

const SELECTED_SOURCE_KEY = 'tw.adventureLibrary.source'

function readStoredSource(): string {
  try {
    return localStorage.getItem(SELECTED_SOURCE_KEY) ?? ''
  } catch {
    return ''
  }
}

function writeStoredSource(id: string): void {
  try {
    localStorage.setItem(SELECTED_SOURCE_KEY, id)
  } catch {
    // Storage blocked: the choice lasts until reload.
  }
}

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback
}

/**
 * The library sources of the player and which one the catalog shows.
 * The pick is remembered per browser; a source that disappeared falls back to the default.
 */
export function useLibrarySources(): UseLibrarySourcesResult {
  const sources = ref<LibrarySource[]>([])
  const defaultSourceId = ref<string | null>(null)
  const allowUserSources = ref(false)
  const selectedSourceId = ref('')
  const sourcesError = ref<string | null>(null)
  const isSavingSources = ref(false)

  const ownSources = computed(() => sources.value.filter((source) => source.kind === 'user'))
  const selectedSource = computed(
    () => sources.value.find((source) => source.id === selectedSourceId.value) ?? null,
  )

  function has(id: string): boolean {
    return sources.value.some((source) => source.id === id)
  }

  /** Keeps the current pick when it still exists, else the stored one, else the default. */
  function applySources(response: LibrarySourcesResponse): void {
    sources.value = response.sources
    defaultSourceId.value = response.default_source_id
    allowUserSources.value = response.allow_user_sources
    selectedSourceId.value = pickSourceId(
      [selectedSourceId.value, readStoredSource(), response.default_source_id],
      response.sources.map((source) => source.id),
    )
  }

  async function loadSources(): Promise<void> {
    sourcesError.value = null
    try {
      applySources(await adventureLibraryService.fetchSources())
    } catch (err) {
      // The catalog still works with the server's default source.
      sourcesError.value = errorMessage(err, 'Failed to load the library sources.')
    }
  }

  function selectSource(id: string): boolean {
    if (!has(id) || id === selectedSourceId.value) {
      return false
    }
    selectedSourceId.value = id
    writeStoredSource(id)
    return true
  }

  /** Saves the player's own sources; returns false and records the message on failure. */
  async function saveOwnSources(list: OwnLibrarySourceInput[]): Promise<boolean> {
    isSavingSources.value = true
    sourcesError.value = null
    try {
      applySources(await adventureLibraryService.saveOwnSources(list))
      return true
    } catch (err) {
      sourcesError.value = errorMessage(err, 'Failed to save the library sources.')
      return false
    } finally {
      isSavingSources.value = false
    }
  }

  function clearSourcesError(): void {
    sourcesError.value = null
  }

  return {
    sources,
    ownSources,
    defaultSourceId,
    allowUserSources,
    selectedSourceId,
    selectedSource,
    sourcesError,
    isSavingSources,
    loadSources,
    selectSource,
    saveOwnSources,
    clearSourcesError,
  }
}
