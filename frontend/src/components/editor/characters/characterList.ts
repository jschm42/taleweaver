/** Search, type and party filter of the editor's Characters page (NPCs). */

export interface ListedCharacter {
  id: string
  name?: string | null
  role?: string | null
  npc_type?: string | null
  metadata_json?: { companion?: { starts_in_party?: boolean } | null } | null
}

const TYPE_LABELS: Record<string, string> = { HUMANOID: 'Humanoid', BEING: 'Being', ANIMAL: 'Animal', MONSTER: 'Monster' }

export function characterTypeOf(npc: ListedCharacter): string {
  return String(npc.npc_type || 'HUMANOID').toUpperCase()
}

export function characterTypeLabel(type: string): string {
  return TYPE_LABELS[type] ?? type
}

export function isCompanion(npc: ListedCharacter): boolean {
  return Boolean(npc.metadata_json?.companion)
}

export function startsInParty(npc: ListedCharacter): boolean {
  return Boolean(npc.metadata_json?.companion?.starts_in_party)
}

/** Every word of the search must occur in the character's ID, name, role or type. */
export function matchesCharacter(npc: ListedCharacter, search: string, type: string, party: string): boolean {
  const npcType = characterTypeOf(npc)
  if (type && npcType !== type) return false
  if (party && isCompanion(npc) !== (party === 'companion')) return false
  const text = `${npc.id} ${npc.name ?? ''} ${npc.role ?? ''} ${npcType}`.toLowerCase()
  return search.toLowerCase().split(/\s+/).every((word) => text.includes(word))
}

export function characterTypeOptions(npcs: ListedCharacter[]): { value: string; label: string }[] {
  const counts = new Map<string, number>()
  for (const npc of npcs) counts.set(characterTypeOf(npc), (counts.get(characterTypeOf(npc)) ?? 0) + 1)
  const options = [...counts].map(([value, count]) => ({ value, label: `${characterTypeLabel(value)} (${count})` }))
  return [{ value: '', label: 'All types' }, ...options.sort((a, b) => a.label.localeCompare(b.label))]
}

export function partyOptions(npcs: ListedCharacter[]): { value: string; label: string }[] {
  const companions = npcs.filter(isCompanion).length
  return [
    { value: '', label: 'Everyone' },
    { value: 'companion', label: `Companions (${companions})` },
    { value: 'other', label: `Other NPCs (${npcs.length - companions})` },
  ]
}
