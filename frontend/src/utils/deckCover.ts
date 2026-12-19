/** Deck cover choice in the deck editor: what is shown, and what is sent when saving. */
import type { CardCatalogItem, DeckCover, DeckCoverChoice, DeckEntry } from '@/types/cards'

export interface CoverCard {
  id: string
  name: string
  url: string
}

/** The illustrated cards of a deck in deck order: the ones that can be its cover. */
export function coverCards(entries: DeckEntry[], catalog: CardCatalogItem[]): CoverCard[] {
  const byId = new Map(catalog.map((item) => [item.id, item.definition]))
  return entries.flatMap((entry) => {
    const card = byId.get(entry.card_id)
    return card?.image_url ? [{ id: entry.card_id, name: card.name, url: card.image_url }] : []
  })
}

export function coverChoice(cover: DeckCover): DeckCoverChoice {
  return { source: cover.source, card_id: cover.card_id, draft_url: null }
}

/** A cover card that was taken out of the deck falls back to the automatic cover. */
export function validCoverChoice(choice: DeckCoverChoice, entries: DeckEntry[]): DeckCoverChoice {
  if (choice.source !== 'card') return choice
  return entries.some((entry) => entry.card_id === choice.card_id)
    ? choice
    : { source: 'auto', card_id: null, draft_url: null }
}

/** The image the deck shows with this choice, mirrors `deck_cover` on the server. */
export function coverUrl(
  choice: DeckCoverChoice,
  ownImageUrl: string | null,
  cards: CoverCard[],
): string | null {
  if (choice.source === 'image') return choice.draft_url ?? ownImageUrl
  const picked = choice.source === 'card' ? cards.find((card) => card.id === choice.card_id) : null
  return (picked ?? cards[0])?.url ?? null
}
