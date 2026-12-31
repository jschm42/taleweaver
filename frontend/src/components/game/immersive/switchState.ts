import { parseMetadata } from '../prompts/promptUtils'

function switchConfig(sw: any): Record<string, any> {
  const config = parseMetadata(sw?.metadata_json).switch
  return config && typeof config === 'object' ? config : {}
}

/** True for dedicated `SWITCH` items (listed in the Switches panel, never auto-taken). */
export function isDedicatedSwitch(entity: any): boolean {
  if (!entity) return false
  return String(entity.item_type || '').toUpperCase() === 'SWITCH'
}

/**
 * True when an item carries switch states (dedicated switches, container switches, or any
 * other non-recipe item with configured states).
 */
export function hasSwitchConfig(entity: any): boolean {
  if (!entity) return false
  const itemType = String(entity.item_type || '').toUpperCase()
  if (itemType === 'CONSTRUCTABLE') return false
  if (itemType === 'SWITCH' || itemType === 'CONTAINER_SWITCH') return true
  const states = switchConfig(entity).states
  if (Array.isArray(states) && states.some((s: any) => String(s || '').trim())) return true
  return Array.isArray(entity.switch_states) && entity.switch_states.some((s: any) => String(s || '').trim())
}

/** ID of a scene switch's current state, e.g. "ON" / "HALF-OPEN" (used for logic, not display). */
export function switchStateId(sw: any): string {
  return String(sw?.switch_state || switchConfig(sw).initial_state || '').toUpperCase()
}

/** In-game text of a state: its label, or the state ID when no label is set. */
export function stateLabel(sw: any, state: string): string {
  const id = String(state || '').toUpperCase()
  const labels = switchConfig(sw).state_labels
  const label = labels && typeof labels === 'object' ? String(labels[id] || '').trim() : ''
  return label || id
}

/** Display text of a scene switch's current state ("—" when unknown). */
export function switchState(sw: any): string {
  const id = switchStateId(sw)
  return id ? stateLabel(sw, id) : '—'
}
