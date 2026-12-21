/** How strong a card is for its price; client-side mirror of backend/engine/cards/power.py. */
import type { CardKind, PowerRating } from '@/types/cards'

/** The share of its allowance a card of each kind uses at power 100. */
const PAR_SHARE: Record<CardKind, number> = { FIGHTER: 0.71, TRICK: 0.47, SEAL: 0.35 }
const WEAK_BELOW = 70
const STRONG_ABOVE = 130
const OVERPOWERED_ABOVE = 150

export const POWER_LABELS: Record<PowerRating, string> = {
  WEAK: 'Underpowered',
  FAIR: 'Balanced',
  STRONG: 'Strong',
  OVERPOWERED: 'Overpowered',
}

export function cardPower(kind: CardKind, used: number, budget: number): number {
  return Math.max(0, Math.floor((100 * used) / budget / PAR_SHARE[kind] + 0.5))
}

export function powerRating(power: number): PowerRating {
  if (power > OVERPOWERED_ABOVE) return 'OVERPOWERED'
  if (power > STRONG_ABOVE) return 'STRONG'
  return power < WEAK_BELOW ? 'WEAK' : 'FAIR'
}
