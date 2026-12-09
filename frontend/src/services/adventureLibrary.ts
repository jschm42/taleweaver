import { apiFetch, type ApiFetchInit } from '@/services/http'
import type {
  AdventureCatalogResponse,
  AdventureInstallResponse,
  AdventureLibraryUpdatesResponse,
  LibrarySourcesResponse,
  OwnLibrarySourceInput,
} from '@/types/adventureLibrary'

const LIBRARY_PATH = '/adventures/library'
// Catalog calls may hit the remote repository, so allow more than the default timeout.
const CATALOG_TIMEOUT_MS = 30000
// An install downloads every file of one adventure (5-25 MB) and imports it in one request.
const INSTALL_TIMEOUT_MS = 10 * 60 * 1000

/** Error raised by the adventure library service; carries the HTTP status (0 = network). */
export class AdventureLibraryError extends Error {
  status: number
  detail: string | null

  constructor(status: number, message: string, detail: string | null = null) {
    super(message)
    this.name = 'AdventureLibraryError'
    this.status = status
    this.detail = detail
  }
}

/** Extracts a readable message from a FastAPI `detail` (string or validation error list). */
function detailToString(detail: unknown): string | null {
  if (typeof detail === 'string') {
    return detail
  }
  if (!Array.isArray(detail)) {
    return null
  }
  const messages = detail
    .map((item: unknown) => (item && typeof item === 'object' ? (item as { msg?: unknown }).msg : null))
    .filter((msg): msg is string => typeof msg === 'string')
  return messages.length > 0 ? messages.join('; ') : null
}

/** Reads the error body without assuming JSON (proxies may return HTML or plain text). */
async function readErrorDetail(res: Response): Promise<string | null> {
  const text = await res.text().catch(() => '')
  if (!text) {
    return null
  }
  try {
    const body: unknown = JSON.parse(text)
    const detail = body && typeof body === 'object' ? (body as { detail?: unknown }).detail : null
    return detailToString(detail)
  } catch {
    // Not JSON: only surface short plain-text bodies, never whole HTML pages.
    return text.length <= 200 && !text.trimStart().startsWith('<') ? text.trim() : null
  }
}

async function request<T>(path: string, fallbackMessage: string, init: ApiFetchInit = {}): Promise<T> {
  let res: Response
  try {
    res = await apiFetch(`${LIBRARY_PATH}${path}`, init)
  } catch {
    throw new AdventureLibraryError(0, `${fallbackMessage} (network error or timeout)`)
  }
  if (!res.ok) {
    const detail = await readErrorDetail(res)
    throw new AdventureLibraryError(res.status, detail ?? `${fallbackMessage} (HTTP ${res.status})`, detail)
  }
  return (await res.json()) as T
}

/** `?source=<id>`; empty for the default source. */
function sourceQuery(sourceId: string): string {
  return sourceId ? `?source=${encodeURIComponent(sourceId)}` : ''
}

/**
 * Service for the adventure library: sources, remote catalog browsing and installs.
 */
export const adventureLibraryService = {
  /** Every source the player can pick, with the admin's default. */
  fetchSources(): Promise<LibrarySourcesResponse> {
    return request('/sources', 'Failed to load the library sources.')
  },

  /** Replaces the player's own sources; built-in and admin sources are not affected. */
  saveOwnSources(sources: OwnLibrarySourceInput[]): Promise<LibrarySourcesResponse> {
    return request('/sources', 'Failed to save the library sources.', {
      method: 'PUT',
      includeJson: true,
      body: JSON.stringify({ sources }),
    })
  },

  fetchCatalog(sourceId = ''): Promise<AdventureCatalogResponse> {
    return request(`/catalog${sourceQuery(sourceId)}`, 'Failed to load the adventure catalog.', {
      timeoutMs: CATALOG_TIMEOUT_MS,
    })
  },

  /** Installed adventures with a newer library version; uses the cached catalog. */
  fetchUpdates(): Promise<AdventureLibraryUpdatesResponse> {
    return request('/updates', 'Failed to check the adventure library for updates.', {
      timeoutMs: CATALOG_TIMEOUT_MS,
    })
  },

  refreshCatalog(sourceId = ''): Promise<AdventureCatalogResponse> {
    return request(`/refresh${sourceQuery(sourceId)}`, 'Failed to refresh the adventure catalog.', {
      method: 'POST',
      timeoutMs: CATALOG_TIMEOUT_MS,
    })
  },

  /** Downloads and imports one adventure; resolves when it is installed. */
  install(id: string, sourceId = ''): Promise<AdventureInstallResponse> {
    return request('/install', 'Failed to install the adventure.', {
      method: 'POST',
      includeJson: true,
      body: JSON.stringify({ id, source: sourceId }),
      timeoutMs: INSTALL_TIMEOUT_MS,
    })
  },
}
