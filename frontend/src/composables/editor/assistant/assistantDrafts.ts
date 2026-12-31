/** Pure helpers for unsaved form values: what to send to the assistant, what to put back. */
import type { FixProposalEntityPatch } from '@/services/adventureService'

export type FieldValues = Record<string, unknown>

/** Largest JSON size of the form values sent along (the server refuses more than 60,000). */
const MAX_VALUES_LENGTH = 50000
/** Long source texts and generated data that say nothing about the element being edited. */
const NEVER_SENT = new Set(['original_prompt', 'original_manifest', 'generation_logs'])

function clone<T>(value: T): T {
  return value === undefined ? value : (JSON.parse(JSON.stringify(value)) as T)
}

export function changedValues(draft: FieldValues | null, saved: FieldValues | null): FieldValues {
  if (!draft) return {}
  const changed: FieldValues = {}
  for (const [key, value] of Object.entries(draft)) {
    if (JSON.stringify(value ?? null) !== JSON.stringify(saved?.[key] ?? null)) changed[key] = clone(value)
  }
  return changed
}

/** Unsaved values without noise; the largest fields are left out when they do not fit. */
export function valuesToSend(values: FieldValues): FieldValues {
  const entries = Object.entries(values)
    .filter(([key]) => !NEVER_SENT.has(key))
    .map(([key, value]) => ({ key, value, size: JSON.stringify(value ?? null).length }))
    .sort((a, b) => a.size - b.size)
  const sent: FieldValues = {}
  let total = 0
  for (const { key, value, size } of entries) {
    total += size + key.length
    if (total > MAX_VALUES_LENGTH) break
    sent[key] = value
  }
  return sent
}

/** Top-level fields of one element that a proposal changes (`soft_rules.X.script` counts as `soft_rules`). */
export function patchedFields(
  patches: FixProposalEntityPatch[],
  targetType: string | undefined,
  targetId: string | undefined,
): string[] {
  const fields = patches
    .filter((patch) => patch.target_type === targetType)
    .filter((patch) => targetType === 'adventure' || sameId(patch.target_id, targetId))
    .flatMap((patch) => Object.keys(patch.field_updates ?? {}))
  return [...new Set(fields.map((field) => field.split('.')[0]))]
}

function sameId(a: string | null | undefined, b: string | null | undefined): boolean {
  return String(a ?? '').trim().toUpperCase() === String(b ?? '').trim().toUpperCase()
}

export function withoutFields(values: FieldValues, fields: string[]): FieldValues {
  return Object.fromEntries(Object.entries(values).filter(([key]) => !fields.includes(key)))
}
