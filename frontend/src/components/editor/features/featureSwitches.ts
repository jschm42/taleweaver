/**
 * Pure rules of the feature switches (backend: engine/features/settings.py). A stored value
 * holds only "on" or "off"; "auto" is the absence of a value and applies when the adventure has
 * the module's content.
 */

export type SwitchState = 'auto' | 'on' | 'off'
export type StoredFeatures = Record<string, string>

export const SWITCH_STATES: { value: SwitchState; label: string }[] = [
  { value: 'auto', label: 'Auto' },
  { value: 'on', label: 'On' },
  { value: 'off', label: 'Off' },
]

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

/** The state a module has in the stored (or drafted) switches. */
export function switchState(stored: unknown, id: string): SwitchState {
  if (!isRecord(stored)) return 'auto'
  const value = String(stored[id] ?? '').trim().toLowerCase()
  return value === 'on' || value === 'off' ? value : 'auto'
}

/**
 * The switches after one module changed: only "on" and "off" are kept, and ``null`` when
 * nothing is switched (the stored form of "all auto").
 */
export function withSwitch(stored: unknown, id: string, state: SwitchState): StoredFeatures | null {
  const next: StoredFeatures = {}
  if (isRecord(stored)) {
    for (const [key, value] of Object.entries(stored)) {
      if (value === 'on' || value === 'off') next[key] = value
    }
  }
  if (state === 'auto') delete next[id]
  else next[id] = state
  return Object.keys(next).length > 0 ? next : null
}

/** Whether two stored (or drafted) switch sets mean the same; "auto" equals a missing value. */
export function sameSwitches(a: unknown, b: unknown): boolean {
  const ids = new Set([a, b].flatMap((stored) => (isRecord(stored) ? Object.keys(stored) : [])))
  return [...ids].every((id) => switchState(a, id) === switchState(b, id))
}

/** Whether a module applies now, for the switch state and whether the adventure has its content. */
export function appliesNow(state: SwitchState, hasContent: boolean): boolean {
  if (state === 'on') return true
  if (state === 'off') return false
  return hasContent
}
