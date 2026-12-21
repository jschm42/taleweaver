/** API client for the player's Talewyrd arenas (`/api/cards/arenas`). */
import { cardsRequest } from '@/services/cardsService'
import type { ArenaImageDraftPayload, ArenaImageSubject, ArenaWritePayload, DefaultArena, DuelArena } from '@/types/cardArenas'

const BASE = '/cards/arenas'

const send = (method: string, body: unknown): { method: string; body: string } => ({
  method,
  body: JSON.stringify(body),
})

export const cardArenasService = {
  async list(): Promise<DuelArena[]> {
    return (await cardsRequest<{ arenas: DuelArena[] }>(BASE)).arenas
  },
  async listDefaults(): Promise<DefaultArena[]> {
    return (await cardsRequest<{ arenas: DefaultArena[] }>(`${BASE}/defaults`)).arenas
  },
  importDefault(key: string): Promise<DuelArena> {
    return cardsRequest(`${BASE}/defaults/${encodeURIComponent(key)}`, { method: 'POST' })
  },
  create(payload: ArenaWritePayload): Promise<DuelArena> {
    return cardsRequest(BASE, send('POST', payload))
  },
  update(id: string, payload: ArenaWritePayload): Promise<DuelArena> {
    return cardsRequest(`${BASE}/${encodeURIComponent(id)}`, send('PUT', payload))
  },
  remove(id: string): Promise<void> {
    return cardsRequest(`${BASE}/${encodeURIComponent(id)}`, { method: 'DELETE' })
  },
  suggestPrompt(subject: ArenaImageSubject): Promise<{ prompt: string }> {
    return cardsRequest(`${BASE}/image/suggest-prompt`, send('POST', subject))
  },
  drawImage(payload: ArenaImageDraftPayload): Promise<{ image_url: string }> {
    return cardsRequest(`${BASE}/image/draft`, send('POST', payload))
  },
  uploadImage(file: File): Promise<{ image_url: string }> {
    const body = new FormData()
    body.append('file', file)
    return cardsRequest(`${BASE}/image/upload`, { method: 'POST', body })
  },
}
