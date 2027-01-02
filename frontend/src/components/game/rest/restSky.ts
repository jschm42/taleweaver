/**
 * restSky — the numbers behind the rest animation: which minute of the day is shown when, where
 * sun and moon stand, and how the sky of a theme is colored. No drawing here.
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
/** Colors of the upper and the lower edge of the sky. */
export type SkyColors = [Rgb, Rgb]

/** Across the sky from 0 (rising) to 1 (setting); null below the horizon. */
type Arc = number | null

export interface SkyState {
  top: Rgb
  bottom: Rgb
  /** 0 in daylight, 1 at night. */
  night: number
  sun: Arc
  moon: Arc
}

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

/** The shown minute of the day; `progress` runs from 0 to 1. */
export function minuteAt(journey: SkyJourney, progress: number): number {
  const eased = progress < 0.5 ? 2 * progress ** 2 : 1 - (2 - 2 * progress) ** 2 / 2
  return wrap(Math.round((journey.start + journey.minutes * eased) * 100) / 100)
}

export function phaseStarts(scene: RestScene | null): Record<DayPhase, number> {
  if (scene?.phase_starts) return scene.phase_starts
  const minutes = DAY_PHASES.map((phase) => {
    const [hours, rest] = DEFAULT_PHASE_STARTS[phase].split(':').map(Number)
    return [phase, hours * 60 + rest] as const
  })
  return Object.fromEntries(minutes) as Record<DayPhase, number>
}

export const mix = (a: Rgb, b: Rgb, share: number): Rgb =>
  [0, 1, 2].map((i) => a[i] + (b[i] - a[i]) * share) as Rgb

export const css = ([r, g, b]: Rgb, alpha = 1): string =>
  `rgba(${Math.round(r)}, ${Math.round(g)}, ${Math.round(b)}, ${alpha})`

function arc(minute: number, rise: number, set: number): Arc {
  const length = wrap(set - rise)
  const since = wrap(minute - rise)
  return since <= length ? since / length : null
}

/** The sky at a minute of the day: night until dawn begins, full daylight between dawn and dusk. */
export function skyAt(
  minute: number,
  starts: Record<DayPhase, number>,
  colors: Record<DayPhase, SkyColors>,
): SkyState {
  const middle = (from: DayPhase, to: DayPhase): number => starts[from] + wrap(starts[to] - starts[from]) / 2
  const stops: [number, DayPhase, number][] = [
    [starts.dawn, 'night', 1],
    [middle('dawn', 'day'), 'dawn', 0.35],
    [starts.day, 'day', 0],
    [starts.dusk, 'day', 0],
    [middle('dusk', 'night'), 'dusk', 0.35],
    [starts.night, 'night', 1],
  ]
  const since = wrap(minute - starts.dawn)
  const next = stops.findIndex(([at]) => wrap(at - starts.dawn) > since)
  const to = stops[next === -1 ? 0 : next]
  const from = stops[next === -1 ? stops.length - 1 : next - 1]
  const share = wrap(minute - from[0]) / (wrap(to[0] - from[0]) || 1)
  return {
    top: mix(colors[from[1]][0], colors[to[1]][0], share),
    bottom: mix(colors[from[1]][1], colors[to[1]][1], share),
    night: from[2] + (to[2] - from[2]) * share,
    sun: arc(minute, starts.dawn, starts.night),
    moon: arc(minute, starts.night, starts.dawn),
  }
}
