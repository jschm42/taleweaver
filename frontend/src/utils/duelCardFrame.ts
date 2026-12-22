import type { CardDefinition } from '@/types/cards'

/** Outer border classes of a duel card, by rarity. */
export const RARITY_HAND_BORDER: Record<CardDefinition['rarity'], string> = {
  COMMON: 'border border-slate-500/60 hover:border-slate-300/80',
  UNCOMMON: 'border-2 border-sky-400/75 ring-1 ring-inset ring-sky-300/25 hover:border-sky-300',
  RARE: 'border-2 border-violet-400/85 ring-1 ring-inset ring-violet-300/35 hover:border-violet-300',
  LEGENDARY:
    'border-2 border-amber-400 ring-2 ring-inset ring-amber-300/45 shadow-lg shadow-amber-500/20 hover:border-amber-200',
}

/** Inner frame classes of rare and legendary cards, empty for the others. */
export function innerRarityFrame(rarity: CardDefinition['rarity']): string {
  if (rarity === 'LEGENDARY') return 'border-amber-300/45'
  if (rarity === 'RARE') return 'border-violet-300/30'
  return ''
}
