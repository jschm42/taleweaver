/** Card sources: browsing packages and installing them (`/api/cards/library`). */
import { cardsRequest } from '@/services/cardsService'
import type {
  CardLibraryCatalog,
  LibraryInstallAnswer,
  LibraryPackageDetails,
  LibraryUpdates,
} from '@/types/cardLibrary'
import type { LibrarySourcesResponse } from '@/types/adventureLibrary'

// The server may have to fetch the index first.
const CATALOG_TIMEOUT_MS = 30000
// The server downloads every file of the package, up to 50 MB.
const INSTALL_TIMEOUT_MS = 5 * 60 * 1000

function query(values: Record<string, string>): string {
  return new URLSearchParams(values).toString()
}

export const cardLibraryService = {
  fetchSources(): Promise<LibrarySourcesResponse> {
    return cardsRequest('/cards/library/sources')
  },
  /** An empty `source` means the admin's default source. */
  fetchCatalog(source: string): Promise<CardLibraryCatalog> {
    return cardsRequest(`/cards/library/catalog?${query({ source })}`, {
      timeoutMs: CATALOG_TIMEOUT_MS,
    })
  },
  refreshCatalog(source: string): Promise<CardLibraryCatalog> {
    return cardsRequest(`/cards/library/refresh?${query({ source })}`, {
      method: 'POST',
      timeoutMs: CATALOG_TIMEOUT_MS,
    })
  },
  fetchPackage(source: string, id: string): Promise<LibraryPackageDetails> {
    return cardsRequest(`/cards/library/package?${query({ source, id })}`, {
      timeoutMs: CATALOG_TIMEOUT_MS,
    })
  },
  /** Newer releases of installed decks and cards, from every source. */
  fetchUpdates(): Promise<LibraryUpdates> {
    return cardsRequest('/cards/library/updates', { timeoutMs: CATALOG_TIMEOUT_MS })
  },
  install(source: string, id: string): Promise<LibraryInstallAnswer> {
    return cardsRequest('/cards/library/install', {
      method: 'POST',
      body: JSON.stringify({ source, id }),
      timeoutMs: INSTALL_TIMEOUT_MS,
    })
  },
}
