import type { CheckGrade, CheckOdds, CheckResult } from '@/types'

/** Player-facing words for dice checks (dialog answers, the rolling die). */

const GRADE_LABELS: Record<CheckGrade, string> = {
  critical: 'Critical success',
  success: 'Success',
  narrow: 'Narrow success',
  failure: 'Failure',
  fumble: 'Fumble'
}

const signed = (value: number): string => (value < 0 ? `− ${-value}` : `+ ${value}`)

/** "very_hard" → "Very hard" */
export const capitalized = (word: string): string => {
  const text = word.replace(/_/g, ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export const gradeLabel = (grade: CheckGrade): string => GRADE_LABELS[grade]

/** "Charisma 14 · medium" */
export const checkTitle = (check: CheckOdds): string =>
  `${capitalized(check.stat)} ${check.attribute} · ${check.difficulty.replace(/_/g, ' ')}`

/** What counts for and against, for the details on hover, focus or on a phone. */
export const checkDetails = (check: CheckOdds): string[] => [
  ...check.bonuses.map(bonus => `${signed(bonus.value).replace(' ', '')} ${bonus.label}`),
  ...(check.narrow_chance ? [`${check.narrow_chance} % more at a price`] : [])
]

/** "5 + 14 + 2 = 21 vs 24" */
export const checkSum = (check: CheckResult): string => {
  const bonus = check.bonus ? ` ${signed(check.bonus)}` : ''
  return `${check.roll} ${signed(check.attribute)}${bonus} = ${check.total} vs ${check.target}`
}
