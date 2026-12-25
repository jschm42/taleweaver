/** Editor shapes of an exit's opening hours (backend: engine/rules/exit_access.py). */
import type { Weekday } from './entity/npcRoutineTypes'

export const MAX_SPANS = 4

/** The stored rule; an empty object means "always open". */
export interface ExitAccess {
  open_hours?: [string, string][]
  /** Empty = every day. */
  days?: Weekday[]
  requires_npc_present?: string
  closed_text?: string
}

export interface OpenSpan {
  from: string
  to: string
}

export interface ExitAccessForm {
  spans: OpenSpan[]
  days: Weekday[]
  requires_npc_present: string
  closed_text: string
}

export function emptySpan(): OpenSpan {
  return { from: '08:00', to: '18:00' }
}

export function accessForm(access: ExitAccess | null | undefined): ExitAccessForm {
  return {
    spans: (access?.open_hours ?? []).map(([from, to]) => ({ from, to })),
    days: [...(access?.days ?? [])],
    requires_npc_present: access?.requires_npc_present ?? '',
    closed_text: access?.closed_text ?? '',
  }
}

/** The save payload; {} takes the rule away. */
export function accessPayload(form: ExitAccessForm): ExitAccess {
  const spans = form.spans.filter((span) => span.from && span.to)
  if (!spans.length && !form.requires_npc_present) return {}
  return {
    open_hours: spans.map((span): [string, string] => [span.from, span.to]),
    days: spans.length ? form.days : [],
    requires_npc_present: form.requires_npc_present,
    closed_text: form.closed_text.trim(),
  }
}
