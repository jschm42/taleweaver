/** Editor shape of an exit's access rule (backend: engine/rules/exit_access.py). */
import type { Weekday } from './entity/npcRoutineTypes'

export const MAX_OPEN_HOURS = 4

export interface ExitAccess {
  open_hours?: [string, string][]
  days?: Weekday[]
  requires_npc_present?: string
  closed_text?: string
}

export interface ExitAccessForm {
  hours: { from: string; to: string }[]
  days: Weekday[]
  npc: string
  closed_text: string
}

export function accessFormFrom(access: ExitAccess | null | undefined): ExitAccessForm {
  return {
    hours: (access?.open_hours ?? []).map(([from, to]) => ({ from, to })),
    days: [...(access?.days ?? [])],
    npc: access?.requires_npc_present ?? '',
    closed_text: access?.closed_text ?? '',
  }
}

/** The save payload; null removes the rule (a closed text alone closes nothing). */
export function accessPayload(form: ExitAccessForm): ExitAccess | null {
  const hours = form.hours.filter((entry) => entry.from && entry.to)
  const npc = form.npc.trim()
  if (!hours.length && !form.days.length && !npc) return null
  return {
    ...(hours.length ? { open_hours: hours.map((entry): [string, string] => [entry.from, entry.to]) } : {}),
    ...(form.days.length ? { days: form.days } : {}),
    ...(npc ? { requires_npc_present: npc } : {}),
    ...(form.closed_text.trim() ? { closed_text: form.closed_text.trim() } : {}),
  }
}
