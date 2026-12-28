/** The four parts of the in-game day (backend: engine/rules/day_phase.py). */

export type DayPhase = 'dawn' | 'day' | 'dusk' | 'night'

export const DAY_PHASES: DayPhase[] = ['dawn', 'day', 'dusk', 'night']

export const DAY_PHASE_LABELS: Record<DayPhase, string> = {
  dawn: 'Dawn',
  day: 'Daytime',
  dusk: 'Dusk',
  night: 'Night',
}

export const DEFAULT_PHASE_STARTS: Record<DayPhase, string> = {
  dawn: '05:00',
  day: '07:00',
  dusk: '18:00',
  night: '20:00',
}

const CLOCK_TIME = /^([01]\d|2[0-3]):([0-5]\d)$/
const DAY_MINUTES = 24 * 60

/** Error text when the four times do not follow each other within one day, else null. */
export function dayPhasesError(raw: unknown): string | null {
  if (!raw || typeof raw !== 'object') return null
  const starts = { ...DEFAULT_PHASE_STARTS, ...(raw as Partial<Record<DayPhase, string>>) }
  const minutes = DAY_PHASES.map((phase) => {
    const match = CLOCK_TIME.exec(String(starts[phase] ?? ''))
    return match ? Number(match[1]) * 60 + Number(match[2]) : null
  })
  if (minutes.includes(null)) return 'Enter a time from 00:00 to 23:59 for each part of the day.'
  const offsets = (minutes as number[]).map((minute) => (minute - (minutes[0] as number) + DAY_MINUTES) % DAY_MINUTES)
  const inOrder = offsets.every((offset, index) => index === 0 || offset > offsets[index - 1])
  return inOrder ? null : 'The times must follow each other: dawn, day, dusk, night.'
}
