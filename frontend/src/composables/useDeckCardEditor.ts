import { ref, type Ref } from 'vue'
import type { CardCatalogItem } from '@/types/cards'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { cardsService } from '@/services/cardsService'

export interface DeckCardEditor {
  open: Ref<boolean>
  item: Ref<CardCatalogItem | null>
  copying: Ref<boolean>
  edit: (item: CardCatalogItem) => void
  /** Originals are changed in a copy that takes their place in the deck. */
  editCopy: (item: CardCatalogItem) => Promise<void>
}

/**
 * Opens the card designer from a deck. `onCopied` puts the copy of an original into the deck
 * in place of the original.
 */
export function useDeckCardEditor(onCopied: (fromId: string, copy: CardCatalogItem) => void): DeckCardEditor {
  const confirm = useConfirm()
  const toast = useToast()
  const open = ref(false)
  const item = ref<CardCatalogItem | null>(null)
  const copying = ref(false)

  function edit(card: CardCatalogItem): void {
    if (card.locked && !card.art_editable) {
      void editCopy(card)
      return
    }
    item.value = card
    open.value = true
  }

  async function editCopy(card: CardCatalogItem): Promise<void> {
    if (copying.value) return
    const ok = await confirm({
      title: 'Make an own copy?',
      message:
        `"${card.definition.name}" is an original and cannot be changed. ` +
        'You get your own copy, and it replaces the original in this deck.',
      confirmLabel: 'Create copy',
    })
    if (!ok) return
    copying.value = true
    try {
      const copy = await cardsService.duplicateCard(card.id)
      onCopied(card.id, copy)
      edit(copy)
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : 'Failed to copy the card.')
    } finally {
      copying.value = false
    }
  }

  return { open, item, copying, edit, editCopy }
}
