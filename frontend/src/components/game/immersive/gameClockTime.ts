/**
 * gameClockTime — parsing of the in-game time shown by the footer clock.
 *
 * The backend sends the time as "HH:MM" or "hh:MM AM/PM" (calendar systems) or as a value in a
 * custom time unit (`isUnits`), which has no time of day.
 */

import type { DayPhase } from '@/utils/dayPhases'

export interface GameTimeView {
  dateShort: string
  time: string
  isUnits?: boolean
  unitName?: string
  value?: string
  /** Time of day from the server, which knows the adventure's own day phases. */
  phase?: DayPhase | null
}

export { DAY_PHASE_LABELS } from '@/utils/dayPhases'

/** Minutes since midnight, or null for time units and unparseable times. */
export function minuteOfDay(gameTime: GameTimeView | null | undefined): number | null {
  if (!gameTime || gameTime.isUnits) {
    return null
  }
  const match = /(\d{1,2}):(\d{2})\s*(AM|PM)?/i.exec(gameTime.time)
  if (!match) {
    return null
  }
  const meridiem = match[3]?.toUpperCase()
  let hours = Number(match[1]) % (meridiem ? 12 : 24)
  if (meridiem === 'PM') {
    hours += 12
  }
  return hours * 60 + Number(match[2])
}

/** The server's phase, else the default phase for the shown time. */
export function phaseOf(gameTime: GameTimeView | null | undefined): DayPhase {
  return gameTime?.phase || dayPhase(minuteOfDay(gameTime))
}

/** Default phase for a minute of the day (noon when unknown). */
export function dayPhase(minute: number | null): DayPhase {
  const hour = (minute ?? 12 * 60) / 60
  if (hour >= 5 && hour < 7) {
    return 'dawn'
  }
  if (hour >= 7 && hour < 18) {
    return 'day'
  }
  if (hour >= 18 && hour < 20) {
    return 'dusk'
  }
  return 'night'
}
