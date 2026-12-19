/** API client for Talewyrd K2 endpoints (`/api/cards`, `/api/decks`, `/api/duels`). */
import { apiFetch } from '@/services/http'
import type {
  CardArtDraftPayload,
  CardArtSubject,
  CardCatalogItem,
  CardCatalogResponse,
  CardDraftResponse,
  CardGeneratePayload,
  CardIdeaPayload,
  CardWritePayload,
  CreateDuelPayload,
  DeckCoverDraftPayload,
  DeckCoverSubject,
  DeckListResponse,
  DeckValidationResult,
  DeckWritePayload,
  DuelAction,
  DuelListResponse,
  DuelView,
  DeckArtJobStatus,
  GenerateCardsImagesPayload,
  GenerateDeckImagesPayload,
  UserDeckRecord,
} from '@/types/cards'

async function failure(res: Response): Promise<Error> {
  const text = await res.text()
  try {
    const body = JSON.parse(text) as { detail?: unknown }
    if (typeof body.detail === 'string') return new Error(body.detail)
  } catch {
    // Non-JSON response body.
  }
  return new Error(text.trim() || `Request failed (${res.status}).`)
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const json = typeof init.body === 'string'
  const res = await apiFetch(path, { ...init, includeJson: json })
  if (!res.ok) throw await failure(res)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

export const cardsService = {
  listCards(): Promise<CardCatalogResponse> {
    return call('/cards')
  },
  getCard(cardId: string): Promise<CardCatalogItem> {
    return call(`/cards/${encodeURIComponent(cardId)}`)
  },
  suggestCardIdea(payload: CardIdeaPayload): Promise<{ text: string }> {
    return call('/cards/idea', { method: 'POST', body: JSON.stringify(payload) })
  },
  generateCardDraft(payload: CardGeneratePayload): Promise<CardDraftResponse> {
    return call('/cards/generate', { method: 'POST', body: JSON.stringify(payload) })
  },
  createCard(payload: CardWritePayload): Promise<CardCatalogItem> {
    return call('/cards', { method: 'POST', body: JSON.stringify(payload) })
  },
  updateCard(cardId: string, payload: CardWritePayload): Promise<CardCatalogItem> {
    return call(`/cards/${encodeURIComponent(cardId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    })
  },
  duplicateCard(cardId: string): Promise<CardCatalogItem> {
    return call(`/cards/${encodeURIComponent(cardId)}/duplicate`, { method: 'POST' })
  },
  deleteCard(cardId: string): Promise<void> {
    return call(`/cards/${encodeURIComponent(cardId)}`, { method: 'DELETE' })
  },
  suggestCardArtPrompt(subject: CardArtSubject): Promise<{ prompt: string }> {
    return call('/cards/art/suggest-prompt', { method: 'POST', body: JSON.stringify(subject) })
  },
  drawCardArt(payload: CardArtDraftPayload): Promise<{ image_url: string }> {
    return call('/cards/art/draft', { method: 'POST', body: JSON.stringify(payload) })
  },
  discardCardArt(imageUrls: string[]): Promise<void> {
    return call('/cards/art/discard', {
      method: 'POST',
      body: JSON.stringify({ image_urls: imageUrls }),
    })
  },
  addCardToDecks(
    cardId: string,
    deckIds: string[],
  ): Promise<{
    card_id: string
    results: Array<{
      deck_id: string
      deck_name: string
      added: boolean
      reason?: string
      validation?: DeckValidationResult
    }>
  }> {
    return call(`/cards/${encodeURIComponent(cardId)}/add-to-decks`, {
      method: 'POST',
      body: JSON.stringify({ deck_ids: deckIds }),
    })
  },
  generateCardsImages(
    payload: GenerateCardsImagesPayload,
  ): Promise<{ job: DeckArtJobStatus }> {
    return call('/cards/generate-images', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },
  getCardsImageJob(): Promise<{ job: DeckArtJobStatus | null }> {
    return call('/cards/generate-images/status')
  },
  cancelCardsImageJob(): Promise<{ job: DeckArtJobStatus | null }> {
    return call('/cards/generate-images/cancel', {
      method: 'POST',
    })
  },
  listDecks(): Promise<DeckListResponse> {
    return call('/decks')
  },
  getDeck(deckId: string): Promise<UserDeckRecord> {
    return call(`/decks/${encodeURIComponent(deckId)}`)
  },
  createDeck(payload: DeckWritePayload): Promise<UserDeckRecord> {
    return call('/decks', { method: 'POST', body: JSON.stringify(payload) })
  },
  cloneStarter(starterId: string): Promise<UserDeckRecord> {
    return call(`/decks/from-starter/${encodeURIComponent(starterId)}`, { method: 'POST' })
  },
  updateDeck(deckId: string, payload: DeckWritePayload): Promise<UserDeckRecord> {
    return call(`/decks/${encodeURIComponent(deckId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    })
  },
  deleteDeck(deckId: string): Promise<void> {
    return call(`/decks/${encodeURIComponent(deckId)}`, { method: 'DELETE' })
  },
  suggestDeckCoverPrompt(subject: DeckCoverSubject): Promise<{ prompt: string }> {
    return call('/decks/cover/suggest-prompt', { method: 'POST', body: JSON.stringify(subject) })
  },
  drawDeckCover(payload: DeckCoverDraftPayload): Promise<{ image_url: string }> {
    return call('/decks/cover/draft', { method: 'POST', body: JSON.stringify(payload) })
  },
  uploadDeckCover(file: File): Promise<{ image_url: string }> {
    const body = new FormData()
    body.append('file', file)
    return call('/decks/cover/upload', { method: 'POST', body })
  },
  validateDeck(payload: DeckWritePayload): Promise<DeckValidationResult> {
    return call('/decks/validate', { method: 'POST', body: JSON.stringify(payload) })
  },
  generateDeckImages(
    deckId: string,
    payload: GenerateDeckImagesPayload,
  ): Promise<{ job: DeckArtJobStatus }> {
    return call(`/decks/${encodeURIComponent(deckId)}/generate-images`, {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },
  getDeckImageJob(deckId: string): Promise<{ job: DeckArtJobStatus | null }> {
    return call(`/decks/${encodeURIComponent(deckId)}/generate-images/status`)
  },
  cancelDeckImageJob(deckId: string): Promise<{ job: DeckArtJobStatus | null }> {
    return call(`/decks/${encodeURIComponent(deckId)}/generate-images/cancel`, {
      method: 'POST',
    })
  },
  listDuels(): Promise<DuelListResponse> {
    return call('/duels')
  },
  createDuel(payload: CreateDuelPayload): Promise<DuelView> {
    return call('/duels', { method: 'POST', body: JSON.stringify(payload) })
  },
  getDuel(duelId: string): Promise<DuelView> {
    return call(`/duels/${encodeURIComponent(duelId)}`)
  },
  sendAction(duelId: string, action: DuelAction): Promise<DuelView> {
    return call(`/duels/${encodeURIComponent(duelId)}/action`, {
      method: 'POST',
      body: JSON.stringify(action),
    })
  },
  sendRemark(duelId: string, message: string): Promise<DuelView> {
    return call(`/duels/${encodeURIComponent(duelId)}/remark`, {
      method: 'POST',
      body: JSON.stringify({ message }),
    })
  },
  deleteDuel(duelId: string): Promise<void> {
    return call(`/duels/${encodeURIComponent(duelId)}`, { method: 'DELETE' })
  },
}
