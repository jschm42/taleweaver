/** API client for Talewyrd K2 endpoints (`/api/cards`, `/api/decks`, `/api/duels`). */
import { apiFetch, type ApiFetchInit } from '@/services/http'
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
  PersonalArtworkPayload,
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

/** One JSON request to the card API; errors carry the server's message. */
export async function cardsRequest<T>(path: string, init: ApiFetchInit = {}): Promise<T> {
  const json = typeof init.body === 'string'
  const res = await apiFetch(path, { ...init, includeJson: json })
  if (!res.ok) throw await failure(res)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

export const cardsService = {
  listCards(): Promise<CardCatalogResponse> {
    return cardsRequest('/cards')
  },
  getCard(cardId: string): Promise<CardCatalogItem> {
    return cardsRequest(`/cards/${encodeURIComponent(cardId)}`)
  },
  suggestCardIdea(payload: CardIdeaPayload): Promise<{ text: string }> {
    return cardsRequest('/cards/idea', { method: 'POST', body: JSON.stringify(payload) })
  },
  generateCardDraft(payload: CardGeneratePayload): Promise<CardDraftResponse> {
    return cardsRequest('/cards/generate', { method: 'POST', body: JSON.stringify(payload) })
  },
  createCard(payload: CardWritePayload): Promise<CardCatalogItem> {
    return cardsRequest('/cards', { method: 'POST', body: JSON.stringify(payload) })
  },
  updateCard(cardId: string, payload: CardWritePayload): Promise<CardCatalogItem> {
    return cardsRequest(`/cards/${encodeURIComponent(cardId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    })
  },
  /** Core and installed cards without artwork may show a picture of the player's own. */
  setPersonalArtwork(cardId: string, payload: PersonalArtworkPayload): Promise<CardCatalogItem> {
    return cardsRequest(`/cards/${encodeURIComponent(cardId)}/artwork`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    })
  },
  duplicateCard(cardId: string): Promise<CardCatalogItem> {
    return cardsRequest(`/cards/${encodeURIComponent(cardId)}/duplicate`, { method: 'POST' })
  },
  deleteCard(cardId: string): Promise<void> {
    return cardsRequest(`/cards/${encodeURIComponent(cardId)}`, { method: 'DELETE' })
  },
  suggestCardArtPrompt(subject: CardArtSubject): Promise<{ prompt: string }> {
    return cardsRequest('/cards/art/suggest-prompt', { method: 'POST', body: JSON.stringify(subject) })
  },
  drawCardArt(payload: CardArtDraftPayload): Promise<{ image_url: string }> {
    return cardsRequest('/cards/art/draft', { method: 'POST', body: JSON.stringify(payload) })
  },
  discardCardArt(imageUrls: string[]): Promise<void> {
    return cardsRequest('/cards/art/discard', {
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
    return cardsRequest(`/cards/${encodeURIComponent(cardId)}/add-to-decks`, {
      method: 'POST',
      body: JSON.stringify({ deck_ids: deckIds }),
    })
  },
  generateCardsImages(
    payload: GenerateCardsImagesPayload,
  ): Promise<{ job: DeckArtJobStatus }> {
    return cardsRequest('/cards/generate-images', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },
  getCardsImageJob(): Promise<{ job: DeckArtJobStatus | null }> {
    return cardsRequest('/cards/generate-images/status')
  },
  cancelCardsImageJob(): Promise<{ job: DeckArtJobStatus | null }> {
    return cardsRequest('/cards/generate-images/cancel', {
      method: 'POST',
    })
  },
  listDecks(): Promise<DeckListResponse> {
    return cardsRequest('/decks')
  },
  getDeck(deckId: string): Promise<UserDeckRecord> {
    return cardsRequest(`/decks/${encodeURIComponent(deckId)}`)
  },
  createDeck(payload: DeckWritePayload): Promise<UserDeckRecord> {
    return cardsRequest('/decks', { method: 'POST', body: JSON.stringify(payload) })
  },
  cloneStarter(starterId: string): Promise<UserDeckRecord> {
    return cardsRequest(`/decks/from-starter/${encodeURIComponent(starterId)}`, { method: 'POST' })
  },
  duplicateDeck(deckId: string): Promise<UserDeckRecord> {
    return cardsRequest(`/decks/${encodeURIComponent(deckId)}/duplicate`, { method: 'POST' })
  },
  updateDeck(deckId: string, payload: DeckWritePayload): Promise<UserDeckRecord> {
    return cardsRequest(`/decks/${encodeURIComponent(deckId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    })
  },
  /** Installed cards that no deck would use any more without this one. */
  async unusedDeckCards(deckId: string): Promise<{ id: string; name: string }[]> {
    const answer = await cardsRequest<{ cards: { id: string; name: string }[] }>(
      `/decks/${encodeURIComponent(deckId)}/unused-cards`,
    )
    return answer.cards
  },
  deleteDeck(deckId: string, removeCards = false): Promise<void> {
    const query = removeCards ? '?remove_cards=true' : ''
    return cardsRequest(`/decks/${encodeURIComponent(deckId)}${query}`, { method: 'DELETE' })
  },
  suggestDeckCoverPrompt(subject: DeckCoverSubject): Promise<{ prompt: string }> {
    return cardsRequest('/decks/cover/suggest-prompt', { method: 'POST', body: JSON.stringify(subject) })
  },
  drawDeckCover(payload: DeckCoverDraftPayload): Promise<{ image_url: string }> {
    return cardsRequest('/decks/cover/draft', { method: 'POST', body: JSON.stringify(payload) })
  },
  uploadDeckCover(file: File): Promise<{ image_url: string }> {
    const body = new FormData()
    body.append('file', file)
    return cardsRequest('/decks/cover/upload', { method: 'POST', body })
  },
  validateDeck(payload: DeckWritePayload): Promise<DeckValidationResult> {
    return cardsRequest('/decks/validate', { method: 'POST', body: JSON.stringify(payload) })
  },
  generateDeckImages(
    deckId: string,
    payload: GenerateDeckImagesPayload,
  ): Promise<{ job: DeckArtJobStatus }> {
    return cardsRequest(`/decks/${encodeURIComponent(deckId)}/generate-images`, {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },
  getDeckImageJob(deckId: string): Promise<{ job: DeckArtJobStatus | null }> {
    return cardsRequest(`/decks/${encodeURIComponent(deckId)}/generate-images/status`)
  },
  cancelDeckImageJob(deckId: string): Promise<{ job: DeckArtJobStatus | null }> {
    return cardsRequest(`/decks/${encodeURIComponent(deckId)}/generate-images/cancel`, {
      method: 'POST',
    })
  },
  listDuels(): Promise<DuelListResponse> {
    return cardsRequest('/duels')
  },
  createDuel(payload: CreateDuelPayload): Promise<DuelView> {
    return cardsRequest('/duels', { method: 'POST', body: JSON.stringify(payload) })
  },
  getDuel(duelId: string): Promise<DuelView> {
    return cardsRequest(`/duels/${encodeURIComponent(duelId)}`)
  },
  sendAction(duelId: string, action: DuelAction): Promise<DuelView> {
    return cardsRequest(`/duels/${encodeURIComponent(duelId)}/action`, {
      method: 'POST',
      body: JSON.stringify(action),
    })
  },
  sendRemark(duelId: string, message: string): Promise<DuelView> {
    return cardsRequest(`/duels/${encodeURIComponent(duelId)}/remark`, {
      method: 'POST',
      body: JSON.stringify({ message }),
    })
  },
  deleteDuel(duelId: string): Promise<void> {
    return cardsRequest(`/duels/${encodeURIComponent(duelId)}`, { method: 'DELETE' })
  },
}
