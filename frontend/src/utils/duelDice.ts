/** The dice of one side, rebuilt from the duel log. */
import type { DuelLogEntry, DuelSide } from '@/types/cards'

export type DieUse = 'attack' | 'ability' | 'ember' | 'sacrifice'

export interface LoggedDie {
  sides: number
  raw_value: number | 'STAR'
  is_star: boolean
  /** What the die was spent on; null while it is still available. */
  use: DieUse | null
  /** The value a spent star die counts as. */
  star_value: number | null
}

export interface LoggedDice {
  dice: LoggedDie[]
  /** The turn of this roll is over; unspent dice are lost. */
  turnOver: boolean
}

/** Dice that tumble in their tray right now. */
export interface DiceRoll {
  indices: number[]
  /** Playback speed of the board; 1 is normal. */
  speed: number
}

export const DIE_TUMBLE_MS = 560
/** Each further die starts this much later. */
export const DIE_STAGGER_MS = 70

/** How long `count` dice tumble at normal speed. */
export function rollTime(count: number): number {
  return DIE_TUMBLE_MS + DIE_STAGGER_MS * Math.max(0, count - 1)
}

/** The CSS timing of one die, or null while it lies still. */
export function tumbleTiming(roll: DiceRoll | null, index: number): Record<string, string> | null {
  const order = roll ? roll.indices.indexOf(index) : -1
  if (!roll || order < 0) return null
  return {
    '--duel-roll-time': `${Math.round(DIE_TUMBLE_MS / roll.speed)}ms`,
    '--duel-roll-delay': `${Math.round((order * DIE_STAGGER_MS) / roll.speed)}ms`,
  }
}

function dieFrom(raw: Record<string, unknown>, value: unknown): LoggedDie {
  const isStar = Boolean(raw.is_star)
  return {
    sides: Number(raw.sides) || 6,
    raw_value: isStar ? 'STAR' : Number(value) || 1,
    is_star: isStar,
    use: null,
    star_value: null,
  }
}

/** From this value on an attack die adds 2 damage instead of 1 (as in dice_actions.py). */
const HIGH_ATTACK_ROLL = 5

/** Damage an attack die adds: 1, or 2 for a high roll; Lucky adds one more. */
export function attackDieBonus(value: number, keywords: string[]): number {
  return (value >= HIGH_ATTACK_ROLL ? 2 : 1) + (keywords.includes('LUCKY') ? 1 : 0)
}

/** The dice given up together, as a sacrifice or as the price of a card. */
function paidDice(entry: DuelLogEntry): number[] {
  if (entry.kind !== 'sacrifice' && entry.kind !== 'play') return []
  return (entry.meta.die_indices as number[] | undefined) ?? []
}

/** The use an event records for a die, or null when it spends none. */
function dieUse(entry: DuelLogEntry): DieUse | null {
  if (entry.kind === 'assign') return 'attack'
  if (entry.kind === 'ability') return 'ability'
  return entry.kind === 'ember' && entry.meta.source === 'die_trade' ? 'ember' : null
}

function replaceAt(dice: LoggedDie[], index: number, die: LoggedDie): LoggedDie[] {
  return dice.map((known, position) => (position === index ? die : known))
}

function applyEntry(dice: LoggedDie[], entry: DuelLogEntry): LoggedDie[] {
  const spent = paidDice(entry)
  if (spent.length > 0) {
    return dice.map((die, index) => (spent.includes(index) ? { ...die, use: 'sacrifice' } : die))
  }
  const index = entry.meta.die_index
  if (typeof index !== 'number' || !dice[index]) return dice
  if (entry.kind === 'reroll') return replaceAt(dice, index, dieFrom(entry.meta, entry.meta.value))
  const use = dieUse(entry)
  if (!use) return dice
  const die = dice[index]
  const starValue = die.is_star && entry.meta.value ? Number(entry.meta.value) : null
  return replaceAt(dice, index, { ...die, use, star_value: starValue })
}

/** The die `side` threw for the first turn; it is put away when the first turn starts. */
function rollOffDie(log: DuelLogEntry[], side: DuelSide): LoggedDie[] {
  const entry = log.filter((item) => item.kind === 'roll_off').at(-1)
  if (!entry || log.some((item) => item.kind === 'turn_start')) return []
  return [dieFrom(entry.meta, entry.meta[side])]
}

/**
 * The latest roll of `side` with every reroll and use since then. The match state cannot show
 * this for the opponent: the whole turn is over when the server answers.
 */
export function diceFromLog(log: DuelLogEntry[], side: DuelSide): LoggedDice {
  const start = log.map((entry) => entry.kind === 'roll' && entry.meta.side === side).lastIndexOf(true)
  if (start < 0) return { dice: rollOffDie(log, side), turnOver: false }
  const rolled = (log[start].meta.dice as Record<string, unknown>[] | undefined) ?? []
  const later = log.slice(start + 1)
  return {
    dice: later
      .filter((entry) => entry.meta.side === side)
      .reduce(applyEntry, rolled.map((die) => dieFrom(die, die.raw_value))),
    turnOver: later.some((entry) => entry.kind === 'turn_start' && entry.meta.side !== side),
  }
}
