import { ref } from 'vue'
import { cardLibraryService } from '@/services/cardLibraryService'
import type { LibraryUpdate } from '@/types/cardLibrary'

/** Newer releases of the player's installed decks and cards, by collection id. */
export function useCardUpdates() {
  const deckUpdates = ref(new Map<string, LibraryUpdate>())
  const cardUpdates = ref(new Map<string, LibraryUpdate>())
  let request = 0

  const byId = (updates: LibraryUpdate[]) => new Map(updates.map((update) => [update.id, update]))

  /** Runs next to the page load: the server may have to ask the sources first. */
  async function loadUpdates(): Promise<void> {
    const current = ++request
    try {
      const found = await cardLibraryService.fetchUpdates()
      if (current !== request) return
      deckUpdates.value = byId(found.decks)
      cardUpdates.value = byId(found.cards)
    } catch {
      // The marks are a hint; the library itself reports why a source fails.
    }
  }

  return { deckUpdates, cardUpdates, loadUpdates }
}
