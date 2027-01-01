/** Editor shapes of a scene's spawners (backend: engine/rules/spawners.py). */
import type { Weekday } from '../entity/npcRoutineTypes'
import type { OpenSpan } from '../exitAccessTypes'

export const MAX_SPAWNERS = 6
export const MAX_COPIES = 10

/** The stored spawner; missing fields mean "always", "no condition" and "never replaced". */
export interface SceneSpawner {
  id?: string
  npc_id: string
  count?: number
  position?: string
  open_hours?: [string, string][]
  /** Empty = every day. */
  days?: Weekday[]
  guard_expression?: string
  respawn_after?: string
}

export interface SpawnerForm {
  id: string
  npc_id: string
  count: number
  position: string
  spans: OpenSpan[]
  days: Weekday[]
  guard_expression: string
  respawn_after: string
}

export function emptySpawner(): SpawnerForm {
  return { id: '', npc_id: '', count: 1, position: '', spans: [], days: [], guard_expression: '', respawn_after: '1d' }
}

export function nightSpan(): OpenSpan {
  return { from: '22:00', to: '05:00' }
}

export function spawnersForm(spawners: SceneSpawner[] | null | undefined): SpawnerForm[] {
  return (spawners ?? []).map((spawner) => ({
    id: spawner.id ?? '',
    npc_id: spawner.npc_id,
    count: spawner.count ?? 1,
    position: spawner.position ?? '',
    spans: (spawner.open_hours ?? []).map(([from, to]) => ({ from, to })),
    days: [...(spawner.days ?? [])],
    guard_expression: spawner.guard_expression ?? '',
    respawn_after: spawner.respawn_after ?? '',
  }))
}

/** The save payload; a spawner without a character is left out. */
export function spawnersPayload(forms: SpawnerForm[]): SceneSpawner[] {
  return forms
    .filter((form) => form.npc_id)
    .map((form) => {
      const spans = form.spans.filter((span) => span.from && span.to)
      return {
        id: form.id,
        npc_id: form.npc_id,
        count: Math.min(MAX_COPIES, Math.max(1, Math.round(Number(form.count)) || 1)),
        position: form.position.trim(),
        open_hours: spans.map((span): [string, string] => [span.from, span.to]),
        days: spans.length ? form.days : [],
        guard_expression: form.guard_expression.trim(),
        respawn_after: String(form.respawn_after).trim(),
      }
    })
}
