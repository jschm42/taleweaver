/**
 * timeSkip — what an item offers that lets time pass or turns it back (a bed, an hourglass).
 *
 * The server counts every duration in clock ticks (backend: engine/rules/resting.py); a tick is
 * a minute on a day clock. Negative ticks go back.
 */
import { restLabel } from './restTime.ts'

export interface TimeSkipOption {
  label: string
  /** As the author wrote it (`6h`, `until morning`); sent back to choose the option. */
  duration: string
  ticks: number
}

export interface TimeSkipView {
  options: TimeSkipOption[]
  free: { min: number; max: number; step: number } | null
  unit_ticks: number
}

/** The item's offer; null when it has none (other items, resting switched off). */
export function timeSkipOf(item: any): TimeSkipView | null {
  const view = item?.time_skip as TimeSkipView | undefined
  return view && (view.options?.length || view.free) ? view : null
}

/** `-120` -> `2 h back`. */
export function timeSkipLabel(ticks: number, unitTicks: number, isUnits: boolean, unitName = 'units'): string {
  const size = Math.abs(ticks)
  const amount = isUnits ? Math.round((size / unitTicks) * 100) / 100 : size
  const label = restLabel(amount, isUnits, unitName) || '0 min'
  return ticks < 0 ? `${label} back` : label
}

/** Where a free choice starts: an hour (or unit) ahead, else the nearest end of the range. */
export function startTicks(free: NonNullable<TimeSkipView['free']>, unitTicks: number): number {
  const wanted = free.max > 0 ? unitTicks : -unitTicks
  const clamped = Math.min(free.max, Math.max(free.min, wanted))
  return free.min + Math.round((clamped - free.min) / free.step) * free.step
}

export function timeSkipCommand(item: any, choice: TimeSkipOption | number): string {
  const duration = typeof choice === 'number' ? `${choice}t` : choice.duration
  return `/time_skip ${item.id || item.name} | ${duration}`
}
