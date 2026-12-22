/** Client-side mirror of backend/engine/cards/rules_text.py for instant designer previews. */

import type {
  AbilityBlock,
  CardBudgetReport,
  CardDefinition,
  CardKind,
  CardRarity,
  DicePrice,
} from '@/types/cards'
import { cardPower, powerRating } from '@/utils/cardPower'
import { growthText, isGrowth } from '@/utils/cardGlossary'
import { scalingText, typicalFactor } from '@/utils/discardScaling'

export interface SelectOptionItem {
  value: string
  label: string
}

export const CARD_KIND_OPTIONS: SelectOptionItem[] = [
  { value: 'FIGHTER', label: 'Fighter' },
  { value: 'TRICK', label: 'Trick' },
  { value: 'SEAL', label: 'Seal' },
]

export const CARD_RARITY_OPTIONS: SelectOptionItem[] = [
  { value: 'COMMON', label: 'Common' },
  { value: 'UNCOMMON', label: 'Uncommon' },
  { value: 'RARE', label: 'Rare' },
  { value: 'LEGENDARY', label: 'Legendary' },
]

export const KEYWORD_KEYS = [
  'SWIFT',
  'WARDEN',
  'BREAKTHROUGH',
  'TOUGH',
  'LUCKY',
  'ECHO',
  'SPARK',
  'TWIN',
  'SLUGGISH',
  'THORNS',
  'WALL',
  'RANGED',
  'SOARING',
  'SKYWATCH',
] as const

export const VALUED_KEYWORDS = new Set<string>(['TOUGH', 'SPARK', 'THORNS', 'WALL'])

export const TRIGGER_OPTIONS: SelectOptionItem[] = [
  { value: 'ON_PLAY', label: 'When played' },
  { value: 'ON_DIE_ASSIGNED', label: 'When a die is assigned' },
  { value: 'ON_ATTACK', label: 'When attacking' },
  { value: 'ON_FALL', label: 'When it falls' },
  { value: 'ON_DAMAGED', label: 'When damaged (once per round)' },
  { value: 'ON_HEALED', label: 'When healed (once per round)' },
  { value: 'ON_TURN_START', label: 'At turn start' },
  { value: 'ON_TURN_END', label: 'At turn end' },
  { value: 'ON_STAR_ROLLED', label: 'When a star is rolled' },
  { value: 'ON_SACRIFICE', label: 'Sacrifice dice' },
]

export const EFFECT_OPTIONS: SelectOptionItem[] = [
  { value: 'DAMAGE', label: 'Deal damage' },
  { value: 'HEAL', label: 'Restore / heal' },
  { value: 'DRAW', label: 'Draw cards' },
  { value: 'EMBER', label: 'Gain Ember' },
  { value: 'REROLL', label: 'Extra reroll' },
  { value: 'DIE_MOD', label: 'Modify die value' },
  { value: 'MIGHT_MOD', label: 'Modify Might' },
  { value: 'GRANT_KEYWORD', label: 'Grant keyword' },
  { value: 'RETURN_TO_HAND', label: 'Return to hand' },
  { value: 'DESTROY', label: 'Destroy a fighter' },
  { value: 'BREAK_SEAL', label: 'Break a seal' },
]

export const TARGET_OPTIONS: SelectOptionItem[] = [
  { value: 'SELF', label: 'This fighter' },
  { value: 'SELF_VITALITY', label: 'Your Vitality' },
  { value: 'ENEMY_VITALITY', label: 'Enemy Vitality' },
  { value: 'OPPOSITE_FIGHTER', label: 'Opposite fighter' },
  { value: 'ENEMY_FIGHTER', label: 'An enemy fighter' },
  { value: 'ALLY_FIGHTER', label: 'An allied fighter' },
  { value: 'ALL_ENEMY_FIGHTERS', label: 'All enemy fighters' },
  { value: 'ALL_ALLY_FIGHTERS', label: 'All allied fighters' },
  { value: 'RANDOM_ENEMY_FIGHTER', label: 'Random enemy fighter' },
  { value: 'ASSIGNED_DIE', label: 'Assigned die' },
  { value: 'ENEMY_SEAL', label: 'An enemy seal' },
]

/** The targets an effect offers; a seal can only be broken, and nothing else can be. */
export function targetOptions(effect: string): SelectOptionItem[] {
  return TARGET_OPTIONS.filter((option) => (option.value === 'ENEMY_SEAL') === (effect === 'BREAK_SEAL'))
}

/** These do the same whatever their amount says. */
export const FLAT_EFFECTS = new Set<string>(['REROLL', 'DESTROY', 'BREAK_SEAL'])

const KEYWORD_LABELS: Record<string, string> = {
  SWIFT: 'Swift',
  WARDEN: 'Warden',
  BREAKTHROUGH: 'Breakthrough',
  TOUGH: 'Tough',
  LUCKY: 'Lucky',
  ECHO: 'Echo',
  SPARK: 'Spark',
  TWIN: 'Twin',
  SLUGGISH: 'Sluggish',
  THORNS: 'Thorns',
  WALL: 'Wall',
  RANGED: 'Ranged',
  SOARING: 'Soaring',
  SKYWATCH: 'Skywatch',
}

const TRIGGER_LABELS: Record<string, string> = Object.fromEntries(
  TRIGGER_OPTIONS.map((o) => [o.value, o.label]),
)

const TARGET_LABELS: Record<string, string> = {
  SELF: 'this fighter',
  SELF_VITALITY: 'your Vitality',
  ENEMY_VITALITY: 'enemy Vitality',
  OPPOSITE_FIGHTER: 'the opposite fighter',
  ENEMY_FIGHTER: 'an enemy fighter',
  ALLY_FIGHTER: 'an allied fighter',
  ALL_ENEMY_FIGHTERS: 'all enemy fighters',
  ALL_ALLY_FIGHTERS: 'all allied fighters',
  RANDOM_ENEMY_FIGHTER: 'a random enemy fighter',
  ASSIGNED_DIE: 'the assigned die',
  ENEMY_SEAL: 'an enemy seal',
}

const KEYWORD_COSTS: Record<string, number> = {
  SWIFT: 1.5,
  WARDEN: 1.5,
  BREAKTHROUGH: 1.0,
  TOUGH: 1.5,
  LUCKY: 1.5,
  ECHO: 2.0,
  SPARK: 1.2,
  TWIN: 1.5,
  SLUGGISH: -1.5,
  THORNS: 1.2,
  WALL: 2.5,
  RANGED: 1.5,
  SOARING: 2.5,
  SKYWATCH: 0.7,
}

const EFFECT_UNIT_COST: Record<string, number> = {
  DAMAGE: 1.1,
  HEAL: 0.9,
  DRAW: 2.2,
  EMBER: 1.5,
  REROLL: 1.0,
  DIE_MOD: 1.2,
  MIGHT_MOD: 1.5,
  GRANT_KEYWORD: 1.8,
  RETURN_TO_HAND: 2.0,
  DESTROY: 6.0,
  BREAK_SEAL: 1.5,
}

const TARGET_MULT: Record<string, number> = {
  ALL_ENEMY_FIGHTERS: 1.8,
  ALL_ALLY_FIGHTERS: 1.7,
  RANDOM_ENEMY_FIGHTER: 0.85,
  OPPOSITE_FIGHTER: 0.9,
}

const TRIGGER_MULT: Record<string, number> = {
  ON_PLAY: 1.0,
  ON_DIE_ASSIGNED: 0.9,
  ON_ATTACK: 1.2,
  ON_FALL: 0.8,
  ON_DAMAGED: 1.2,
  ON_HEALED: 0.9,
  ON_TURN_START: 1.3,
  ON_TURN_END: 1.2,
  ON_STAR_ROLLED: 0.75,
}

export const MAX_SACRIFICE_DICE = 3

const SACRIFICE_MULT: Record<number, number> = { 1: 0.75, 2: 0.5, 3: 0.35 }
const GROWTH_MULT = 1.2

/** The number of dice an ability costs, or 0 when it takes no sacrifice. */
export function sacrificeCost(ab: AbilityBlock): number {
  return ab.trigger === 'ON_SACRIFICE' ? (ab.dice_cost ?? 1) : 0
}

function round2(value: number): number {
  return Math.round(value * 100) / 100
}

export function parseKeywordTag(raw: string): { key: string; value: number } {
  const parts = raw.trim().toUpperCase().split(':', 2)
  const key = parts[0] || ''
  const parsed = parts[1] ? Number.parseInt(parts[1], 10) : 1
  const value = Number.isFinite(parsed) && parsed > 0 ? parsed : 1
  return { key, value }
}

export function formatKeywordTag(raw: string): string {
  const { key, value } = parseKeywordTag(raw)
  const label = KEYWORD_LABELS[key] || key
  return VALUED_KEYWORDS.has(key) ? `${label} ${value}` : label
}

function formatCondition(ability: AbilityBlock): string {
  const parts: string[] = []
  if (ability.die_exact != null) {
    parts.push(`on a die of exactly ${ability.die_exact}`)
  } else if (ability.die_min != null) {
    parts.push(`with a die of ${ability.die_min} or more`)
  }
  if (ability.pair) {
    parts.push('if you have a pair')
  }
  return parts.join(' and ')
}

function formatEffect(ability: AbilityBlock): string {
  const target = TARGET_LABELS[ability.target] ?? 'this fighter'
  const amt = ability.amount
  const sign = amt >= 0 ? '+' : ''
  const drawNoun = amt === 1 ? 'card' : 'cards'
  const kw = ability.keyword ? formatKeywordTag(ability.keyword) : ''
  switch (ability.effect) {
    case 'DAMAGE':
      return `deal ${amt} damage to ${target}`
    case 'HEAL':
      return `restore ${amt} to ${target}`
    case 'DRAW':
      return `draw ${amt} ${drawNoun}`
    case 'EMBER':
      return `gain ${amt} Ember`
    case 'REROLL':
      return 'gain an extra reroll'
    case 'DIE_MOD':
      return `give ${target} ${sign}${amt}`
    case 'MIGHT_MOD':
      return `give ${target} ${sign}${amt} Might`
    case 'GRANT_KEYWORD':
      return kw ? `grant ${kw} to ${target}` : 'apply effect'
    case 'RETURN_TO_HAND':
      return `return ${target} to its owner's hand`
    case 'DESTROY':
      return `destroy ${target}`
    case 'BREAK_SEAL':
      return `break ${target}`
    default:
      return 'apply effect'
  }
}

/** The dice a card costs in words, e.g. "2 dice showing 6" or "2 matching dice". */
export function renderDicePrice(price: DicePrice): string {
  if (price.matching) return `${price.count} matching dice`
  const text = `${price.count} ${price.count === 1 ? 'die' : 'dice'}`
  if (price.die_exact != null) return `${text} showing ${price.die_exact}`
  return price.die_min != null ? `${text} of ${price.die_min} or more` : text
}

export function triggerLabel(trigger: string): string {
  return TRIGGER_LABELS[trigger] ?? trigger
}

export function abilityEffectText(ability: AbilityBlock): string {
  return formatEffect(ability) + scalingText(ability.per_discard)
}

export function renderCardRulesText(
  card: Pick<CardDefinition, 'kind' | 'dice_price' | 'duration' | 'keywords' | 'abilities'>,
): string {
  const sentences: string[] = []
  if (card.dice_price) sentences.push(`Costs ${renderDicePrice(card.dice_price)}.`)
  if (card.kind === 'SEAL') {
    if (card.duration == null) {
      sentences.push('Permanent seal.')
    } else {
      sentences.push(`Lasts ${card.duration} ${card.duration === 1 ? 'turn' : 'turns'}.`)
    }
  }
  if (card.keywords.length > 0) {
    sentences.push(`${card.keywords.map(formatKeywordTag).join(', ')}.`)
  }
  for (const ab of card.abilities) {
    const cond = formatCondition(ab)
    const effect = abilityEffectText(ab)
    if (ab.trigger === 'ON_DIE_ASSIGNED' && cond) {
      sentences.push(`${cond.charAt(0).toUpperCase() + cond.slice(1)}: ${effect}.`)
      continue
    }
    if (isGrowth(ab)) {
      sentences.push(`Each sacrificed die: ${growthText(ab)}.`)
      continue
    }
    const dice = sacrificeCost(ab)
    if (dice > 0) {
      sentences.push(`Sacrifice ${dice} ${dice === 1 ? 'die' : 'dice'}: ${effect}.`)
      continue
    }
    const trigger = triggerLabel(ab.trigger)
    sentences.push(cond ? `${trigger} ${cond}: ${effect}.` : `${trigger}: ${effect}.`)
  }
  return sentences.join(' ')
}

/** Thorns and Wall count by their number, every other granted keyword the same. */
function grantedKeywordCost(ab: AbilityBlock): number {
  const { key, value } = parseKeywordTag(ab.keyword ?? '')
  return key === 'THORNS' || key === 'WALL' ? KEYWORD_COSTS[key] * value : EFFECT_UNIT_COST.GRANT_KEYWORD
}

function abilityCost(ab: AbilityBlock): number {
  const unit = EFFECT_UNIT_COST[ab.effect] ?? 1.0
  const magnitude = Math.max(1, Math.abs(ab.amount))
  const plain = FLAT_EFFECTS.has(ab.effect) ? unit : unit * magnitude
  const base = ab.effect === 'GRANT_KEYWORD' ? grantedKeywordCost(ab) : plain
  const triggerMult = isGrowth(ab) ? GROWTH_MULT : SACRIFICE_MULT[sacrificeCost(ab)] ?? TRIGGER_MULT[ab.trigger] ?? 1.0
  let cost = base * (TARGET_MULT[ab.target] ?? 1.0) * triggerMult * typicalFactor(ab.per_discard)
  if (ab.die_min != null && ab.die_min >= 4) {
    cost *= 0.85 - (ab.die_min - 4) * 0.08
  }
  if (ab.die_exact != null) {
    cost *= 0.55
  }
  if (ab.pair) {
    cost *= 0.7
  }
  return cost
}

/** What the dice add to the budget: the rarer the faces on a d6, the more. */
function dicePricePoints(price: DicePrice): number {
  let chance = 1
  if (price.matching) chance = price.count === 2 ? 0.45 : 0.05
  else if (price.die_exact != null) chance = 1 / 6
  else if (price.die_min != null) chance = Math.max(1, 7 - price.die_min) / 6
  return price.count * (2.0 + 2.5 * (1 - chance))
}

export function evaluateCardBudget(card: {
  kind: CardKind
  cost: number
  dice_price?: DicePrice | null
  might: number
  endurance: number
  duration?: number | null
  keywords: string[]
  abilities: AbilityBlock[]
  rarity: CardRarity
}): CardBudgetReport {
  const dicePoints = card.dice_price ? dicePricePoints(card.dice_price) : 0
  const budget = 3.0 + card.cost * 3.0 + (card.rarity === 'LEGENDARY' ? 1.0 : 0.0) + dicePoints
  let used = card.kind === 'FIGHTER' ? card.might * 1.4 + card.endurance * 1.0 : 0.0
  for (const raw of card.keywords) {
    const { key, value } = parseKeywordTag(raw)
    const kwCost = KEYWORD_COSTS[key] ?? 0
    used += kwCost * (VALUED_KEYWORDS.has(key) ? value : 1)
  }
  const sealMult =
    card.kind !== 'SEAL'
      ? 1.0
      : card.duration == null
        ? 1.3
        : Math.min(1.25, 0.7 + card.duration * 0.15)
  const abilityPoints = card.abilities.reduce((sum, ab) => sum + abilityCost(ab), 0)
  used += abilityPoints * sealMult
  const usedR = round2(used)
  const budgetR = round2(budget)
  const power = cardPower(card.kind, usedR, budgetR)
  return {
    used: usedR,
    budget: budgetR,
    margin: round2(budgetR - usedR),
    power,
    rating: powerRating(power),
  }
}
