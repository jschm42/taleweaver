/**
 * Human-readable duration/interval helpers for status effects and consumables.
 * Translates internal atomic ticks to/from the adventure's configured clock units
 * (minutes/hours/custom days in calendar mode, custom units/sub-units, or turn counts).
 */

import type { TimeForm } from '@/utils/timeSettings'

export interface AdventureClockContext {
  clockEnabled: boolean
  isUnits: boolean
  unitName: string
  unitSingular: string
  subUnitName: string
  dayLabelSingular: string
  dayLabelPlural: string
  ticksPerUnit: number
  ticksPerTurn: number
}

export type DurationUnitKey = 'turns' | 'minutes' | 'hours' | 'days' | 'units' | 'ticks'

export interface DurationUnitOption {
  value: DurationUnitKey
  label: string
}

const MINUTES_PER_HOUR = 60
const MINUTES_PER_DAY = 1440

function singularize(word: string): string {
  const clean = word.trim()
  if (clean.length > 2 && clean.toLowerCase().endsWith('s')) {
    return clean.slice(0, -1)
  }
  return clean
}

function pluralizeWord(word: string): string {
  const clean = word.trim()
  if (!clean) return 'Days'
  return clean.toLowerCase().endsWith('s') ? clean : `${clean}s`
}

export function getAdventureClockContext(source: TimeForm | null | undefined): AdventureClockContext {
  const cfg = (source?.time_config || {}) as Record<string, unknown>
  const isUnits = source?.time_system === 'units' || source?.time_system === 'custom_units'
  const clockEnabled = source?.clock_enabled !== false
  const dayLabelRaw = String(cfg.day_label || 'Day').trim() || 'Day'
  const dayLabelSingular = singularize(dayLabelRaw)
  const dayLabelPlural = pluralizeWord(dayLabelRaw)

  if (isUnits) {
    const unitName = String(cfg.unit_name || 'Cycles').trim() || 'Units'
    const unitSingular = singularize(unitName)
    const ticksPerUnit = Math.max(1, Math.round(Number(cfg.ticks_per_unit || 1) || 1))
    const subUnitName = String(cfg.sub_unit_name || (ticksPerUnit > 1 ? 'steps' : unitName)).trim() || 'steps'
    const pacingUnits = Number(source?.time_per_turn ?? 1) || 1
    const rawTicksPerTurn = cfg.ticks_per_turn != null ? Number(cfg.ticks_per_turn) : pacingUnits * ticksPerUnit
    return {
      clockEnabled,
      isUnits: true,
      unitName,
      unitSingular,
      subUnitName,
      dayLabelSingular,
      dayLabelPlural,
      ticksPerUnit,
      ticksPerTurn: Math.max(1, Math.round(rawTicksPerTurn || 1)),
    }
  }
  const ticksPerTurn = Math.max(1, Math.round(Number(source?.time_per_turn ?? 5) || 5))
  return {
    clockEnabled,
    isUnits: false,
    unitName: 'Minutes',
    unitSingular: 'minute',
    subUnitName: 'Minutes',
    dayLabelSingular,
    dayLabelPlural,
    ticksPerUnit: 1,
    ticksPerTurn,
  }
}

export function durationUnitOptions(
  tickMode: string | undefined,
  ctx: AdventureClockContext,
): DurationUnitOption[] {
  if (tickMode === 'turns') {
    return [{ value: 'turns', label: 'Turns' }]
  }
  if (!ctx.isUnits) {
    return [
      { value: 'minutes', label: 'Minutes' },
      { value: 'hours', label: 'Hours' },
      { value: 'days', label: ctx.dayLabelPlural },
    ]
  }
  if (ctx.ticksPerUnit > 1) {
    return [
      { value: 'units', label: ctx.unitName },
      { value: 'ticks', label: ctx.subUnitName },
    ]
  }
  return [{ value: 'units', label: ctx.unitName }]
}

export function splitTicksForInput(
  ticks: number | null | undefined,
  tickMode: string | undefined,
  ctx: AdventureClockContext,
): { value: number | null; unit: DurationUnitKey } {
  const options = durationUnitOptions(tickMode, ctx)
  const fallbackUnit = options[0]?.value || 'minutes'
  if (ticks === null || ticks === undefined || Number.isNaN(Number(ticks))) {
    return { value: null, unit: fallbackUnit }
  }
  const num = Number(ticks)
  if (tickMode === 'turns') return { value: num, unit: 'turns' }
  if (!ctx.isUnits) {
    if (num > 0 && num % MINUTES_PER_DAY === 0) return { value: num / MINUTES_PER_DAY, unit: 'days' }
    if (num > 0 && num % MINUTES_PER_HOUR === 0) return { value: num / MINUTES_PER_HOUR, unit: 'hours' }
    return { value: num, unit: 'minutes' }
  }
  if (ctx.ticksPerUnit > 1 && (num <= 0 || num % ctx.ticksPerUnit !== 0)) {
    return { value: num, unit: 'ticks' }
  }
  return { value: ctx.ticksPerUnit > 1 ? num / ctx.ticksPerUnit : num, unit: 'units' }
}

export function combineInputToTicks(
  value: number | null,
  unit: DurationUnitKey,
  tickMode: string | undefined,
  ctx: AdventureClockContext,
): number | null {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return null
  const num = Number(value)
  if (tickMode === 'turns' || unit === 'turns') return Math.round(num)
  if (!ctx.isUnits) {
    if (unit === 'days') return Math.round(num * MINUTES_PER_DAY)
    if (unit === 'hours') return Math.round(num * MINUTES_PER_HOUR)
    return Math.round(num)
  }
  if (unit === 'units') return Math.round(num * ctx.ticksPerUnit)
  return Math.round(num)
}

function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`
}

export function formatHumanTicks(
  ticks: number | null | undefined,
  tickMode: string | undefined,
  ctx: AdventureClockContext,
): string {
  if (ticks === null || ticks === undefined) return ''
  const num = Math.round(Number(ticks))
  if (tickMode === 'turns') return plural(num, 'turn', 'turns')
  if (!ctx.isUnits) {
    if (num > 0 && num % MINUTES_PER_DAY === 0) {
      return plural(num / MINUTES_PER_DAY, ctx.dayLabelSingular.toLowerCase(), ctx.dayLabelPlural.toLowerCase())
    }
    if (num > 0 && num % MINUTES_PER_HOUR === 0) return plural(num / MINUTES_PER_HOUR, 'hour', 'hours')
    return plural(num, 'minute', 'minutes')
  }
  if (ctx.ticksPerUnit > 1 && num % ctx.ticksPerUnit !== 0) {
    return plural(num, singularize(ctx.subUnitName), ctx.subUnitName)
  }
  const units = ctx.ticksPerUnit > 1 ? num / ctx.ticksPerUnit : num
  return plural(units, ctx.unitSingular, ctx.unitName)
}

function approxTurnsNote(ticks: number, ctx: AdventureClockContext): string {
  const approx = Math.max(1, Math.round(ticks / ctx.ticksPerTurn))
  const base = `~${plural(approx, 'turn', 'turns')}`
  return ctx.isUnits && ctx.ticksPerUnit > 1 ? `${base}, ${ticks} steps` : base
}

export function describeEffectSchedule(
  params: {
    durationTicks?: number | null
    intervalTicks?: number | null
    maxTicks?: number | null
    tickMode?: string
  },
  ctx: AdventureClockContext,
): string {
  const mode = params.tickMode || 'time_ticks'
  const dur = params.durationTicks
  const iv = params.intervalTicks
  const maxRepeats = params.maxTicks

  if (!iv || iv <= 0) {
    if (dur == null) return 'Passive effect that stays active until cured or removed by a script.'
    if (mode === 'turns') return `Passive effect lasting ${formatHumanTicks(dur, mode, ctx)}.`
    return `Passive effect lasting ${formatHumanTicks(dur, mode, ctx)} (${approxTurnsNote(dur, ctx)} at current turn pacing).`
  }

  const ivText =
    mode === 'turns'
      ? `every ${formatHumanTicks(iv, mode, ctx)}`
      : `every ${formatHumanTicks(iv, mode, ctx)} (${approxTurnsNote(iv, ctx)})`

  if (dur == null && maxRepeats == null) {
    return `Repeats ${ivText} until cured.`
  }
  if (dur != null) {
    const durRepeats = Math.floor(dur / iv)
    const total = maxRepeats != null ? Math.min(durRepeats, maxRepeats) : durRepeats
    const durSuffix = mode === 'turns' ? '' : ` (${approxTurnsNote(dur, ctx)})`
    return `Repeats ${ivText} for ${formatHumanTicks(dur, mode, ctx)}${durSuffix} — ${plural(total, 'time', 'times')} total.`
  }
  return `Repeats ${ivText} up to ${plural(Number(maxRepeats), 'time', 'times')}, then expires.`
}
