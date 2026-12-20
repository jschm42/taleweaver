import { ref, type Ref } from 'vue'
import type { TalewyrdFighterData } from '@/components/portal/cards/arena/types'
import type { DuelSide } from '@/types/cards'
import { sealDuration, type LoggedSeal } from '@/utils/duelSeals'

export interface DuelPreview {
  cardId: string
  side: DuelSide
  /** Null for a seal. */
  fighter: TalewyrdFighterData | null
  /** How long a seal still lasts. */
  sealNote: string
  x: number
  y: number
}

/** Height of the floating card preview with a small margin. */
const PREVIEW_H = 356
const PREVIEW_W = 232
const GAP = 14

/** Beside the cursor, but never below the window's edge. */
function position(event: MouseEvent, x = event.clientX + GAP): { x: number; y: number } {
  return { x, y: Math.max(0, Math.min(event.clientY - 12, window.innerHeight - PREVIEW_H)) }
}

/** Left of the whole column, so the preview leaves the other seals visible. */
function besideSeals(event: MouseEvent): number {
  const column = event.currentTarget instanceof Element ? event.currentTarget.closest('ul') : null
  const left = column?.getBoundingClientRect().left ?? event.clientX
  return Math.max(0, left - GAP - PREVIEW_W)
}

/** The card shown beside the cursor while it is over a fighter or a seal on the board. */
export function useDuelPreview(): {
  preview: Ref<DuelPreview | null>
  previewFighter: (fighter: TalewyrdFighterData | null, event: MouseEvent | null) => void
  previewSeal: (side: DuelSide, seal: LoggedSeal | null, event: MouseEvent | null) => void
} {
  const preview = ref<DuelPreview | null>(null)

  function previewFighter(fighter: TalewyrdFighterData | null, event: MouseEvent | null): void {
    preview.value =
      fighter && event ? { cardId: fighter.cardId, side: fighter.side, fighter, sealNote: '', ...position(event) } : null
  }

  function previewSeal(side: DuelSide, seal: LoggedSeal | null, event: MouseEvent | null): void {
    preview.value =
      seal && event
        ? { cardId: seal.cardId, side, fighter: null, sealNote: sealDuration(seal.turnsLeft), ...position(event, besideSeals(event)) }
        : null
  }

  return { preview, previewFighter, previewSeal }
}
