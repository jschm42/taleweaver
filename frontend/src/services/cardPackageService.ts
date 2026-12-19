/** Import and export of `.cardz` and `.deckz` packages. */
import { apiFetch } from '@/services/http'
import type {
  ImportDecisions,
  ImportPlan,
  ImportResult,
  PackageMeta,
} from '@/types/cardPackages'

// Packages hold up to 50 MB of artwork.
const TRANSFER_TIMEOUT_MS = 180000

async function request(path: string, body: FormData | object): Promise<Response> {
  const isForm = body instanceof FormData
  const res = await apiFetch(path, {
    method: 'POST',
    body: isForm ? body : JSON.stringify(body),
    includeJson: !isForm,
    timeoutMs: TRANSFER_TIMEOUT_MS,
  })
  if (res.ok) return res
  const detail = await res
    .json()
    .then((data: { detail?: unknown }) => data.detail)
    .catch(() => null)
  throw new Error(typeof detail === 'string' ? detail : `Request failed (${res.status}).`)
}

function fileName(res: Response, fallback: string): string {
  const match = /filename\*=UTF-8''([^;]+)/i.exec(res.headers.get('Content-Disposition') || '')
  return match ? decodeURIComponent(match[1]) : fallback
}

async function download(path: string, body: object, fallback: string): Promise<void> {
  const res = await request(path, body)
  const url = URL.createObjectURL(await res.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = fileName(res, fallback)
  anchor.click()
  URL.revokeObjectURL(url)
}

export const cardPackageService = {
  exportCards(cardIds: string[], meta: PackageMeta): Promise<void> {
    return download('/cards/export', { card_ids: cardIds, package: meta }, 'cards.cardz')
  },
  exportDeck(deckId: string, meta: PackageMeta): Promise<void> {
    return download(`/decks/${encodeURIComponent(deckId)}/export`, { package: meta }, 'deck.deckz')
  },
  /** Checks a file and returns what importing it would do. Nothing is added yet. */
  async previewImport(file: File): Promise<ImportPlan> {
    const body = new FormData()
    body.append('file', file)
    return (await (await request('/cards/import/preview', body)).json()) as ImportPlan
  },
  async confirmImport(importId: string, decisions: ImportDecisions): Promise<ImportResult> {
    const res = await request(`/cards/import/${encodeURIComponent(importId)}`, decisions)
    return (await res.json()) as ImportResult
  },
}
