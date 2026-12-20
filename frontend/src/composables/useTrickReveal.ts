import { onBeforeUnmount, shallowRef, type ShallowRef } from 'vue'
import type { CardDefinition } from '@/types/cards'

/** Real time, so the card can be read whatever the animation speed is. */
const REVEAL_MS = 4500
const REVEAL_FAST_MS = 3000

export interface TrickReveal {
  /** The card in the middle of the board. */
  card: ShallowRef<CardDefinition | null>
  /** Shows the card; resolves when its time is up or the player dismisses it. */
  reveal: (card: CardDefinition) => Promise<void>
  dismiss: () => void
}

/** Holds the board while the player reads a trick the opponent just played. */
export function useTrickReveal(fast: () => boolean): TrickReveal {
  const card = shallowRef<CardDefinition | null>(null)
  let timer = 0
  let finish: (() => void) | null = null

  function dismiss(): void {
    window.clearTimeout(timer)
    card.value = null
    finish?.()
    finish = null
  }

  function reveal(played: CardDefinition): Promise<void> {
    dismiss()
    card.value = played
    return new Promise((resolve) => {
      finish = resolve
      timer = window.setTimeout(dismiss, fast() ? REVEAL_FAST_MS : REVEAL_MS)
    })
  }

  onBeforeUnmount(dismiss)
  return { card, reveal, dismiss }
}
