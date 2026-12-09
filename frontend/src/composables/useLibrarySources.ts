import { computed, ref, type ComputedRef, type Ref } from 'vue'
import { adventureLibraryService } from '@/services/adventureLibrary'
import type { LibrarySource, LibrarySourcesResponse } from '@/types/adventureLibrary'
import { pickSourceId } from '@/utils/librarySources'

export interface UseLibrarySourcesResult {
  /** Built-in and admin sources; players cannot change them. */
  sources: Ref<LibrarySource[]>
  defaultSourceId: Ref<string | null>
  /** The source the catalog shows; empty = the server's default (before sources loaded). */
  selectedSourceId: Ref<string>
  selectedSource: ComputedRef<LibrarySource | null>
  sourcesError: Ref<string | null>
  loadSources: () => Promise<void>
  selectSource: (id: string) => boolean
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
 * The library sources and which one the catalog shows.
 * The pick is remembered per browser; a source that disappeared falls back to the default.
 */
export function useLibrarySources(): UseLibrarySourcesResult {
  const sources = ref<LibrarySource[]>([])
  const defaultSourceId = ref<string | null>(null)
  const selectedSourceId = ref('')
  const sourcesError = ref<string | null>(null)

  const selectedSource = computed(
    () => sources.value.find((source) => source.id === selectedSourceId.value) ?? null,
  )

  /** Keeps the current pick when it still exists, else the stored one, else the default. */
  function applySources(response: LibrarySourcesResponse): void {
    sources.value = response.sources
    defaultSourceId.value = response.default_source_id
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
    const known = sources.value.some((source) => source.id === id)
    if (!known || id === selectedSourceId.value) {
      return false
    }
    selectedSourceId.value = id
    writeStoredSource(id)
    return true
  }

  return {
    sources,
    defaultSourceId,
    selectedSourceId,
    selectedSource,
    sourcesError,
    loadSources,
    selectSource,
  }
}
