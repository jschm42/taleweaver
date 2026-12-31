/** Editor shapes of the dice checks an author places (backend: engine/checks/authored.py). */

export const CHECK_STATS = ['strength', 'dexterity', 'intelligence', 'wisdom', 'charisma'] as const
export const CHECK_LEVELS = ['easy', 'medium', 'hard', 'very_hard'] as const
export const CHECK_GRADES = ['critical', 'success', 'narrow', 'failure', 'fumble'] as const
export const MAX_CHECKS = 8

export type CheckStat = (typeof CHECK_STATS)[number]
export type CheckLevel = (typeof CHECK_LEVELS)[number]
export type CheckGrade = (typeof CHECK_GRADES)[number]

const TARGETS: Record<CheckLevel, number> = { easy: 16, medium: 20, hard: 24, very_hard: 28 }
const LEVEL_LABELS: Record<CheckLevel, string> = { easy: 'Easy', medium: 'Medium', hard: 'Hard', very_hard: 'Very hard' }
const MAX_BONUS = 4

export interface CheckBonus {
  label: string
  value: number
  if?: string
}

export interface AuthoredCheck {
  id: string
  attempt: string
  stat: CheckStat
  difficulty: CheckLevel
  bonuses: CheckBonus[]
  guard_expression: string
  secret: string
  outcomes: Partial<Record<CheckGrade, string>>
  retry: boolean
  on_success_script: string
  on_failure_script: string
}

/** A stored check; older or generated ones may lack fields. */
export type StoredCheck = Partial<AuthoredCheck>

export function emptyCheck(): AuthoredCheck {
  return {
    id: '',
    attempt: '',
    stat: 'charisma',
    difficulty: 'medium',
    bonuses: [],
    guard_expression: '',
    secret: '',
    outcomes: {},
    retry: false,
    on_success_script: '',
    on_failure_script: '',
  }
}

/** Editable copies, so the form never writes into the loaded data. */
export function checksForm(stored: StoredCheck[] | null | undefined): AuthoredCheck[] {
  return (stored ?? []).map((check) => ({
    ...emptyCheck(),
    ...check,
    bonuses: (check.bonuses ?? []).map((bonus) => ({ ...bonus })),
    outcomes: { ...check.outcomes },
  }))
}

/** The save payload: checks without an attempt and bonuses without a name are left out. */
export function checksPayload(checks: AuthoredCheck[] | undefined): AuthoredCheck[] {
  return (checks ?? [])
    .filter((check) => check.attempt.trim())
    .map((check) => ({ ...check, bonuses: check.bonuses.filter((bonus) => bonus.label.trim()) }))
}

export interface CheckFormFields {
  checks: AuthoredCheck[]
  /** One line per entry. */
  red_lines_text: string
}

type CheckSource = { checks?: StoredCheck[] | null; red_lines?: string[] | null } | null | undefined

export function checkFormFields(source?: CheckSource): CheckFormFields {
  return { checks: checksForm(source?.checks), red_lines_text: (source?.red_lines ?? []).join('\n') }
}

/** Only characters have red lines. */
export function checkSavePayload(
  data: Partial<CheckFormFields>,
  isNpc: boolean,
): { checks: AuthoredCheck[]; red_lines?: string[] } {
  const lines = String(data.red_lines_text ?? '').split('\n').map((line) => line.trim()).filter(Boolean)
  return { checks: checksPayload(data.checks), ...(isNpc ? { red_lines: lines } : {}) }
}

/** Chance of a full success in percent (backend: checks/core.py, a 20 always succeeds, a 1 never). */
export function checkChance(attribute: number, level: CheckLevel, bonus = 0): number {
  const needed = TARGETS[level] - attribute - Math.max(-MAX_BONUS, Math.min(MAX_BONUS, bonus))
  return Math.max(1, Math.min(19, 21 - needed)) * 5
}

export function levelOptions(attribute: number | null): { value: CheckLevel; label: string }[] {
  return CHECK_LEVELS.map((level) => ({
    value: level,
    label: attribute === null ? LEVEL_LABELS[level] : `${LEVEL_LABELS[level]} (${checkChance(attribute, level)} %)`,
  }))
}
