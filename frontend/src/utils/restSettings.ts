/**
 * Resting rules in the editor: the adventure's (`time_config.resting`) and those of an item that
 * moves the clock (`time_skip`). Same shapes as backend engine/rules/resting.py.
 */

export interface RestEffects {
  hp_per_hour: number
  stamina_per_hour: number
  mana_per_hour: number
  apply_status_effects: string[]
  cure_status_effects: string[]
  min_duration: string
}

export interface RestingConfig {
  enabled: boolean
  command_enabled: boolean
  min_duration: string
  max_duration: string
  effects: RestEffects
}

export interface TimeSkipOptionConfig {
  label: string
  duration: string
}

export interface TimeSkipConfig {
  options: TimeSkipOptionConfig[]
  free_choice: boolean
  min_duration: string
  max_duration: string
  /** null: what the adventure's resting rules say. */
  effects: RestEffects | null
}

export const MAX_TIME_SKIP_OPTIONS = 12
export const OPTION_LABEL_MAX = 60
export const DURATION_MAX = 30
export const DURATION_EXAMPLES = '6h, 1h 30m, until 07:00, until morning; back in time: -2h, back to 20:00'

const LENGTH = /^([+-]\s*)?(\d+(\.\d+)?|\d+:[0-5]\d|(\d+(\.\d+)?\s*(w|d|h|m|t|u|weeks?|days?|hours?|hrs?|min(ute)?s?|units?|ticks?)\s*)+)$/i
const MOMENT = /^(until|back to) (([01]?\d|2[0-3]):[0-5]\d|dawn|day|morning|noon|dusk|evening|night|midnight)$/i

/** A plain duration such as `6h` or `-90m`. */
export const isLength = (text: string): boolean => LENGTH.test(text.trim())

/** A duration an option may use; times of day only exist on a day clock. */
export function isSkipDuration(text: string, isUnits: boolean): boolean {
  const clean = text.trim().replace(/\s+/g, ' ')
  if (MOMENT.test(clean)) return !isUnits
  // Custom time units have no days and weeks.
  if (isUnits && /\d\s*[dw]/i.test(clean)) return false
  return isLength(clean) && /[1-9]/.test(clean)
}

const share = (value: unknown): number => Math.max(0, Math.min(100, Math.round(Number(value) || 0)))
const text = (value: unknown): string => String(value ?? '')
const ids = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : [])

export function readRestEffects(raw: unknown): RestEffects {
  const source = (raw && typeof raw === 'object' ? raw : {}) as Partial<RestEffects>
  return {
    hp_per_hour: share(source.hp_per_hour),
    stamina_per_hour: share(source.stamina_per_hour),
    mana_per_hour: share(source.mana_per_hour),
    apply_status_effects: ids(source.apply_status_effects),
    cure_status_effects: ids(source.cure_status_effects),
    min_duration: text(source.min_duration),
  }
}

export function readResting(raw: unknown): RestingConfig {
  const source = (raw && typeof raw === 'object' ? raw : {}) as Partial<RestingConfig>
  return {
    enabled: source.enabled !== false,
    command_enabled: source.command_enabled !== false,
    min_duration: text(source.min_duration),
    max_duration: text(source.max_duration),
    effects: readRestEffects(source.effects),
  }
}

export function readTimeSkip(raw: unknown): TimeSkipConfig {
  const source = (raw && typeof raw === 'object' ? raw : {}) as Partial<TimeSkipConfig>
  const options = Array.isArray(source.options) ? source.options : []
  return {
    options: options.map((option) => ({ label: text(option?.label), duration: text(option?.duration) })),
    free_choice: source.free_choice === true,
    min_duration: text(source.min_duration) || '30m',
    max_duration: text(source.max_duration) || '24h',
    effects: source.effects ? readRestEffects(source.effects) : null,
  }
}

/** What a new bed offers, until the author changes it. */
export function defaultTimeSkip(isUnits: boolean): TimeSkipConfig {
  const options = isUnits
    ? [{ label: 'Rest for 4 units', duration: '4u' }]
    : [
        { label: 'Sleep for 6 hours', duration: '6h' },
        { label: 'Sleep until morning', duration: 'until morning' },
      ]
  return { ...readTimeSkip(null), options }
}

const lengthProblem = (value: string): string | undefined =>
  value.trim() && !isLength(value) ? 'A duration such as 30m, 6h or 1h 30m.' : undefined

/** Field errors of the resting rules, for the Resting page and the save bar. */
export function restingErrors(raw: unknown): Record<string, string> {
  const resting = readResting(raw)
  const found: Record<string, string | undefined> = {
    rest_min: lengthProblem(resting.min_duration),
    rest_max: lengthProblem(resting.max_duration),
    rest_effects_min: lengthProblem(resting.effects.min_duration),
  }
  return Object.fromEntries(Object.entries(found).filter((entry): entry is [string, string] => Boolean(entry[1])))
}

/** Whether the item offers something and every time in it can be read. */
export function isTimeSkipValid(raw: unknown, isUnits: boolean): boolean {
  const config = readTimeSkip(raw)
  if (!config.options.length && !config.free_choice) return false
  const ends = config.free_choice ? [config.min_duration, config.max_duration] : []
  return config.options.every(({ duration }) => isSkipDuration(duration, isUnits))
    && ends.every(isLength)
    && !lengthProblem(config.effects?.min_duration ?? '')
}
