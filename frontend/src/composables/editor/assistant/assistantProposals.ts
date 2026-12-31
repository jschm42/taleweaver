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
  /** The new element this patch completes; without it the patch cannot be applied. */
  needs?: string
  fields: FieldChange[]
  usedBy: string[]
}

const NEW = 'new_'
const DELETE = 'delete_'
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
  if (type.startsWith(NEW)) return `New ${label} ${patch.target_id ?? ''}`.trim()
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
      needs: isNew ? undefined : created.get(String(patch.target_id ?? '').toUpperCase()),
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

/** Whether a change is part of the selection: neither it nor the element it belongs to is left out. */
export function isSelected(change: PatchChange, excluded: ReadonlySet<string>): boolean {
  return !excluded.has(change.key) && !(change.needs && excluded.has(change.needs))
}

/** The proposal without the changes the author left out. */
export function selectedProposal(proposal: AssistantProposal, excluded: ReadonlySet<string>): AssistantProposal {
  const changes = patchChanges(proposal)
  const patches = proposal.patches
    .map((patch, index) => {
      if (!isSelected(changes[index], excluded)) return null
      const kept = Object.entries(patch.field_updates ?? {}).filter(([field]) => !excluded.has(`${index}:${field}`))
      return { ...patch, field_updates: Object.fromEntries(kept) }
    })
    .filter((patch) => patch !== null)
    .filter((patch) => patch.target_type.startsWith(DELETE) || Object.keys(patch.field_updates).length > 0)
  return { ...proposal, patches }
}
