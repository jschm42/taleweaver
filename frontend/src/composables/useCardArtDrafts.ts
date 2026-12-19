import { computed, onBeforeUnmount, ref } from 'vue'
import type { CardArtSubject, DeckArtQuality } from '@/types/cards'
import { cardsService } from '@/services/cardsService'

/**
 * Artwork drafts of the card designer and the deck cover. Every generated or uploaded image is
 * a draft; the card or deck only takes one over when it is saved with it. Everything else is deleted on the server.
 */
export function useCardArtDrafts() {
  const savedUrl = ref<string | null>(null)
  const drafts = ref<string[]>([])
  /** The chosen draft, null = the artwork the card already has. */
  const selected = ref<string | null>(null)
  const drawing = ref(false)
  /** The page was left; an image that arrives now belongs to nobody. */
  let closed = false

  const currentUrl = computed(() => selected.value ?? savedUrl.value)

  function discard(urls: string[]): void {
    if (urls.length === 0) return
    // Best effort: the server prunes left-over drafts after a day.
    void cardsService.discardCardArt(urls).catch(() => undefined)
  }

  /** Starts over with a card's stored artwork and drops all open drafts. */
  function reset(url: string | null): void {
    discard(drafts.value)
    drafts.value = []
    selected.value = null
    savedUrl.value = url
  }

  /** The card was saved: its artwork is `url` now, a kept draft was moved by the server. */
  function settle(url: string | null): void {
    drafts.value = drafts.value.filter((draft) => draft !== selected.value)
    reset(url)
  }

  /** Adds the image `create` makes on the server as a draft, selects it and returns its URL. */
  async function add(create: () => Promise<{ image_url: string }>): Promise<string> {
    drawing.value = true
    try {
      const { image_url } = await create()
      if (closed) discard([image_url])
      else drafts.value = [...drafts.value, image_url]
      selected.value = image_url
      return image_url
    } finally {
      drawing.value = false
    }
  }

  async function draw(subject: CardArtSubject, style: string, quality: DeckArtQuality): Promise<void> {
    await add(() => cardsService.drawCardArt({ ...subject, image_style: style || null, quality }))
  }

  function remove(url: string): void {
    drafts.value = drafts.value.filter((draft) => draft !== url)
    if (selected.value === url) selected.value = null
    discard([url])
  }

  onBeforeUnmount(() => {
    closed = true
    reset(null)
  })

  return { savedUrl, drafts, selected, drawing, currentUrl, reset, settle, add, draw, remove }
}
