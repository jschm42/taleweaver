/** The dice a card or an ability asks for, so they can be shown as pictures instead of words. */
import type { AbilityBlock, DicePrice } from '@/types/cards'

export interface DiceNeed {
  count: number
  exact: number | null
  min: number | null
  /** All spent dice must show the same face (stars wild). */
  matching?: boolean
  /** The dice are given up, whatever they show. */
  burning: boolean
}

export function priceNeed(price: DicePrice): DiceNeed {
  const base: DiceNeed = {
    count: price.count,
    exact: price.die_exact ?? null,
    min: price.die_min ?? null,
    burning: false,
  }
  return price.matching ? { ...base, matching: true } : base
}

/** Null for abilities that need no die. */
export function abilityNeed(ability: AbilityBlock): DiceNeed | null {
  if (ability.trigger === 'ON_SACRIFICE') {
    return { count: ability.dice_cost ?? 1, exact: null, min: null, burning: true }
  }
  const need = { count: 1, exact: ability.die_exact ?? null, min: ability.die_min ?? null, burning: false }
  const asksForFace = need.exact !== null || need.min !== null
  return asksForFace || ability.trigger === 'ON_DIE_ASSIGNED' ? need : null
}

/** The need in words, for screen readers. */
export function needLabel(need: DiceNeed): string {
  const dice = need.count === 1 ? '1 die' : `${need.count} dice`
  if (need.burning) return `sacrifice ${dice}`
  if (need.matching) return `${need.count} matching dice`
  if (need.exact !== null) return `${dice} showing ${need.exact}`
  return need.min !== null ? `${dice} of ${need.min} or more` : `${dice} of any face`
}
