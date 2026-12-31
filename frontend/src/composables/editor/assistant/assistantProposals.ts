/** Proposal cards: what changes field by field, and the part of a proposal the author selected. */
import type { AssistantPatch, AssistantProposal } from '@/services/assistantService'

export interface FieldChange {
  /** Identifies the change in the selection. */
  key: string
  field: string
  label: string
  before: unknown
  after: unknown
}

export interface PatchChange {
  key: string
  target: string
  description: string
  /** New elements are selected as a whole, fields of existing ones one by one. */
  isNew: boolean
  isDeletion: boolean
  /** The new elements this patch refers to; without them it cannot be applied. */
  needs: string[]
  fields: FieldChange[]
  usedBy: string[]
}

const NEW = 'new_'
const DELETE = 'delete_'
const ROUTE_SEPARATOR = '->'
const LINK_FIELD = /(_id|^item_to_unlock)$/
const KIND_LABELS: Record<string, string> = {
  npc: 'character',
  object: 'item',
  sequence: 'chapter',
  protagonist: 'playable character',
}

const capitalized = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1)

function targetLabel(patch: AssistantPatch): string {
  const type = patch.target_type
  const kind = type.replace(/^(new|delete)_/, '')
  const label = KIND_LABELS[kind] ?? kind
  if (type === 'adventure') return 'Adventure'
  if (type.startsWith(NEW)) return `New ${label} ${patch.target_id ?? ''}`.replace(ROUTE_SEPARATOR, ' → ').trim()
  const name = patch.target_name || patch.target_id || ''
  return `${type.startsWith(DELETE) ? `Delete ${label}` : capitalized(label)} ${name}`.trim()
}

/** `on_interact_script` reads "On interact script". */
export function fieldLabel(field: string): string {
  return capitalized(field.replace(/^soft_rules\.(.+)\.(\w+)$/, 'soft rule $1: $2').replace(/_/g, ' '))
}

export function valueText(value: unknown): string {
  if (value === null || value === undefined || value === '') return ''
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (typeof value !== 'object') return String(value)
  const simpleList = Array.isArray(value) && value.every((entry) => typeof entry !== 'object')
  return simpleList ? value.join('\n') : JSON.stringify(value, null, 2)
}

/** Ids a patch names: its target, the ends of a route, and elements in its fields (scene, key item, ...). */
function requiredIds(patch: AssistantPatch): string[] {
  const linked = Object.entries(patch.field_updates ?? {}).filter(([field]) => LINK_FIELD.test(field)).map(([, value]) => value)
  const target = String(patch.target_id ?? '')
  return [target, ...target.split(ROUTE_SEPARATOR), ...linked].map((id) => String(id ?? '').trim().toUpperCase())
}

export function patchChanges(proposal: AssistantProposal): PatchChange[] {
  const created = new Map(
    proposal.patches
      .map((patch, index) => [patch, String(index)] as const)
      .filter(([patch]) => patch.target_type.startsWith(NEW))
      .map(([patch, key]) => [String(patch.target_id).toUpperCase(), key]),
  )
  return proposal.patches.map((patch, index) => {
    const isNew = patch.target_type.startsWith(NEW)
    const key = String(index)
    return {
      key,
      target: targetLabel(patch),
      description: patch.description || '',
      isNew,
      isDeletion: patch.target_type.startsWith(DELETE),
      needs: [...new Set(requiredIds(patch).map((id) => created.get(id)))]
        .filter((needed) => needed !== undefined && needed !== key) as string[],
      usedBy: patch.used_by ?? [],
      fields: Object.entries(patch.field_updates ?? {}).map(([field, after]) => ({
        key: `${key}:${field}`,
        field,
        label: fieldLabel(field),
        before: patch.previous?.[field],
        after,
      })),
    }
  })
}

/** Keys of the changes that cannot be applied because a new element they need is left out. */
export function blockedChanges(changes: PatchChange[], excluded: ReadonlySet<string>): Set<string> {
  const byKey = new Map(changes.map((change) => [change.key, change]))
  const isMissing = (key: string): boolean => excluded.has(key) || Boolean(byKey.get(key)?.needs.some(isMissing))
  return new Set(changes.filter((change) => change.needs.some(isMissing)).map((change) => change.key))
}

/** The proposal without the changes the author left out. */
export function selectedProposal(proposal: AssistantProposal, excluded: ReadonlySet<string>): AssistantProposal {
  const blocked = blockedChanges(patchChanges(proposal), excluded)
  const patches = proposal.patches
    .map((patch, index) => {
      if (excluded.has(String(index)) || blocked.has(String(index))) return null
      const kept = Object.entries(patch.field_updates ?? {}).filter(([field]) => !excluded.has(`${index}:${field}`))
      return { ...patch, field_updates: Object.fromEntries(kept) }
    })
    .filter((patch) => patch !== null)
    .filter((patch) => patch.target_type.startsWith(DELETE) || Object.keys(patch.field_updates).length > 0)
  return { ...proposal, patches }
}
