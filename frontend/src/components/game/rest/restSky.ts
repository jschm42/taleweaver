/**
 * restSky — the numbers behind the rest animation: which minute of the day is shown when, where
 * sun and moon stand on the dial, and the light of that hour. No drawing here.
 */
import { DAY_PHASES, DEFAULT_PHASE_STARTS, type DayPhase } from '../../../utils/dayPhases.ts'

/** The `rest` event of the turn stream (backend: engine/turn/rest_scene.py). */
export interface RestScene {
  /** Clock ticks that passed; negative: time turned back, 0: a short rest without the clock. */
  ticks: number
  duration: string
  start_minute: number | null
  phase_starts: Record<DayPhase, number> | null
  interrupted: boolean
  item_name: string | null
}

export type Rgb = [number, number, number]
const DAY_MINUTES = 24 * 60
/** Without a time of day the sky is only a picture: an evening turns into a morning. */
const SYMBOLIC_NIGHT = { start: 17 * 60 + 30, minutes: 14 * 60 }
const SYMBOLIC_BREAK = { start: 14 * 60, minutes: 150 }

const wrap = (minute: number): number => ((minute % DAY_MINUTES) + DAY_MINUTES) % DAY_MINUTES

/** More than a day turns the sky once plus the remainder: whole weeks would flicker. */
function shownMinutes(ticks: number): number {
  const size = Math.abs(ticks)
  return Math.sign(ticks) * (size > DAY_MINUTES ? DAY_MINUTES + (size % DAY_MINUTES) : size)
}

export interface SkyJourney {
  start: number
  minutes: number
}

export function skyJourney(scene: RestScene): SkyJourney {
  if (scene.start_minute !== null) return { start: scene.start_minute, minutes: shownMinutes(scene.ticks) }
  if (!scene.ticks) return SYMBOLIC_BREAK
  const { start, minutes } = SYMBOLIC_NIGHT
  return scene.ticks > 0 ? { start, minutes } : { start: start + minutes, minutes: -minutes }
}

/** Minutes shown as passed so far (negative: back); `progress` runs from 0 to 1, slow at both ends. */
export function passedAt(journey: SkyJourney, progress: number): number {
  const eased = progress < 0.5 ? 2 * progress ** 2 : 1 - (2 - 2 * progress) ** 2 / 2
  return journey.minutes * eased
}

/** The shown minute of the day. */
export function minuteAt(journey: SkyJourney, progress: number): number {
  return wrap(Math.round((journey.start + passedAt(journey, progress)) * 100) / 100)
}

/** Clockwise degrees from the top of the dial: the sun is up at noon, the moon opposite. */
export const sunAngle = (minute: number): number => wrap(minute - DAY_MINUTES / 2) / 4

/** The trail on the dial, behind the body that stands in the upper half when the rest begins. */
export function trailAt(journey: SkyJourney, progress: number): { from: number; length: number } {
  const sun = sunAngle(journey.start)
  const body = sun > 90 && sun < 270 ? sun + 180 : sun
  const turn = Math.max(-360, Math.min(360, passedAt(journey, progress) / 4))
  return { from: (body + Math.min(0, turn)) % 360, length: Math.abs(turn) }
}

export function phaseStarts(scene: RestScene | null): Record<DayPhase, number> {
  if (scene?.phase_starts) return scene.phase_starts
  const minutes = DAY_PHASES.map((phase) => {
    const [hours, rest] = DEFAULT_PHASE_STARTS[phase].split(':').map(Number)
    return [phase, hours * 60 + rest] as const
  })
  return Object.fromEntries(minutes) as Record<DayPhase, number>
}

const channels = (hex: string): number[] => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16))

function blend(a: string, b: string, share: number): string {
  const [from, to] = [channels(a), channels(b)]
  return `rgb(${from.map((value, i) => Math.round(value + (to[i] - value) * share)).join(', ')})`
}

/** The light at a minute of the day: night until dawn begins, full daylight between dawn and dusk. */
export function lightAt(
  minute: number,
  starts: Record<DayPhase, number>,
  colors: Record<DayPhase, string>,
): string {
  const middle = (from: DayPhase, to: DayPhase): number => starts[from] + wrap(starts[to] - starts[from]) / 2
  const stops: [number, DayPhase][] = [
    [starts.dawn, 'night'],
    [middle('dawn', 'day'), 'dawn'],
    [starts.day, 'day'],
    [starts.dusk, 'day'],
    [middle('dusk', 'night'), 'dusk'],
    [starts.night, 'night'],
  ]
  const since = wrap(minute - starts.dawn)
  const next = stops.findIndex(([at]) => wrap(at - starts.dawn) > since)
  const to = stops[next === -1 ? 0 : next]
  const from = stops[next === -1 ? stops.length - 1 : next - 1]
  const share = wrap(minute - from[0]) / (wrap(to[0] - from[0]) || 1)
  return blend(colors[from[1]], colors[to[1]], share)
}
