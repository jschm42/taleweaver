/** Abilities that are as strong as a discard pile is high. */
import type { AbilityBlock, DiscardScaling } from '@/types/cards'

/** Number of cards in both discard piles, seen from the side that owns the card. */
export interface PileSizes {
  own: number
  enemy: number
}

export const SCALABLE_EFFECTS = new Set(['DAMAGE', 'HEAL', 'DRAW', 'EMBER', 'MIGHT_MOD'])
export const MAX_DISCARD_STEP = 5
/** What a pile holds when such a card is usually played; for the point budget only. */
const TYPICAL_PILE = 4

export function scalingText(scaling: DiscardScaling | null | undefined): string {
  if (!scaling) return ''
  const cards = scaling.cards === 1 ? 'card' : `${scaling.cards} cards`
  return ` for every ${cards} in ${scaling.pile === 'OWN' ? 'your' : "your opponent's"} discard pile`
}

export function typicalFactor(scaling: DiscardScaling | null | undefined): number {
  return scaling ? TYPICAL_PILE / scaling.cards : 1
}

/** The ability with the fixed amount it has at these pile sizes. */
export function abilityNow(ability: AbilityBlock, piles: PileSizes): AbilityBlock {
  const scaling = ability.per_discard
  if (!scaling) return ability
  const size = scaling.pile === 'OWN' ? piles.own : piles.enemy
  return { ...ability, amount: ability.amount * Math.floor(size / scaling.cards), per_discard: null }
}
