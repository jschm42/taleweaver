/**
 * restTime — the numbers behind the Rest dialog (backend: engine/rules/rest_time.py).
 *
 * `amount` counts minutes on a day clock and whole units in time systems without a time of day.
 */
import { DEFAULT_PHASE_STARTS, type DayPhase } from './dayPhases.ts'

/** The longest rest: 24 hours, or 24 units. */
const MAX_UNITS = 24
const DAY_MINUTES = 24 * 60

export interface RestScale {
  isUnits: boolean
  min: number
  max: number
  step: number
}

/** The author's limits for `/rest`, counted in clock ticks by the server. */
export interface RestRange {
  min: number
  max: number
  unit_ticks: number
}

export interface RestPreset {
  id: string
  label: string
  amount: number
  /** Sent instead of the duration, so the server's clock decides when that time is. */
  until?: string
}

interface RestClock {
  isUnits: boolean
  /** Minutes since midnight; null when the time system has no time of day. */
  minute: number | null
  dayPhases?: Partial<Record<DayPhase, string>> | null
}

export function restScale(isUnits: boolean, range?: RestRange | null): RestScale {
  const ticks = isUnits ? range?.unit_ticks || 1 : 1
  const step = isUnits ? 1 : 30
  const max = Math.max(step, Math.floor((range?.max ?? MAX_UNITS * (isUnits ? ticks : 60)) / ticks))
  const least = Math.ceil((range?.min ?? step) / ticks)
  return { isUnits, min: Math.min(max, Math.max(step, Math.ceil(least / step) * step)), max, step }
}

/** The presets the author's limits allow; the longest possible rest when none fits. */
export function allowedPresets(presets: RestPreset[], scale: RestScale, unitName = 'units'): RestPreset[] {
  const allowed = presets.filter(({ amount }) => amount >= scale.min && amount <= scale.max)
  if (allowed.length) return allowed
  return [{ id: 'max', label: restLabel(scale.max, scale.isUnits, unitName), amount: scale.max }]
}

/** Minutes from `minute` to the next `HH:MM`; a full day when it is that time right now. */
export function minutesUntil(minute: number, time: string): number {
  const [hours, minutes] = time.split(':').map(Number)
  return (hours * 60 + minutes - minute + DAY_MINUTES) % DAY_MINUTES || DAY_MINUTES
}

function untilPreset(id: string, label: string, phase: DayPhase, clock: RestClock): RestPreset[] {
  if (clock.minute === null) return []
  const time = clock.dayPhases?.[phase] || DEFAULT_PHASE_STARTS[phase]
  return [{ id, label, amount: minutesUntil(clock.minute, time), until: time }]
}

export function restPresets(clock: RestClock, unitName = 'units'): RestPreset[] {
  if (clock.isUnits) {
    return [1, 4, 8].map((amount) => ({ id: `u${amount}`, label: `${amount} ${unitName}`, amount }))
  }
  return [
    ...[1, 4, 8].map((hours) => ({ id: `h${hours}`, label: `${hours} h`, amount: hours * 60 })),
    ...untilPreset('morning', 'Until morning', 'day', clock),
    ...untilPreset('nightfall', 'Until nightfall', 'night', clock),
  ]
}

/** `570` -> `9 h 30 min`. */
export function restLabel(amount: number, isUnits: boolean, unitName = 'units'): string {
  if (isUnits) return `${amount} ${unitName}`
  const hours = Math.floor(amount / 60)
  const minutes = amount % 60
  return [hours ? `${hours} h` : '', minutes ? `${minutes} min` : ''].filter(Boolean).join(' ')
}

/** The time of day after the rest, in the format the clock shows (24 or 12 hours). */
export function restEnd(minute: number, amount: number, twelveHours: boolean): string {
  const end = ((minute + amount) % DAY_MINUTES + DAY_MINUTES) % DAY_MINUTES
  const hours = Math.floor(end / 60)
  const minutes = String(end % 60).padStart(2, '0')
  if (!twelveHours) return `${String(hours).padStart(2, '0')}:${minutes}`
  return `${String(hours % 12 || 12).padStart(2, '0')}:${minutes} ${hours >= 12 ? 'PM' : 'AM'}`
}

export function restCommand(amount: number, isUnits: boolean, until?: string): string {
  if (until) return `/rest until ${until}`
  return isUnits ? `/rest ${amount}` : `/rest ${amount}m`
}
