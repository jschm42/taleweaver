/**
 * Who holds which item in the adventure (characters, players' own characters, NPCs,
 * containers), and whether giving it to somebody takes it away from a holder.
 * The server moves items by the same rules (`entity_update/item_holders.py`).
 */

export type ItemHolderKind = 'character' | 'library-kit' | 'npc' | 'container'

export interface ItemHolder {
  kind: ItemHolderKind
  id: string
  name: string
  /** An NPC that can join the party (sidekick). */
  companion?: boolean
}

type ItemRef = string | { id?: string } | null | undefined

export interface HoldingEntity {
  id?: string
  name?: string | null
  entity_type?: string
  item_type?: string | null
  inventory?: ItemRef[] | null
  metadata_json?: { companion?: unknown } | null
}

export interface HoldingCharacter {
  id: string
  name: string
  starting_inventory: string[]
  starting_equipment: Record<string, string>
}

export interface HolderSources {
  entities: HoldingEntity[]
  characters: HoldingCharacter[]
  libraryKit: { inventory: string[]; equipment: Record<string, string> }
}

export const LIBRARY_KIT_HOLDER: ItemHolder = { kind: 'library-kit', id: 'LIBRARY_KIT', name: "players' own characters" }

const CONTAINER_TYPES = ['CONTAINER', 'CONTAINER_SWITCH']

export function isContainerType(itemType: string | null | undefined): boolean {
  return CONTAINER_TYPES.includes(String(itemType ?? '').toUpperCase())
}

function entityHolder(entity: HoldingEntity): ItemHolder | null {
  const id = String(entity.id ?? '')
  const name = entity.name || id
  if (String(entity.entity_type ?? '').toUpperCase() === 'NPC') {
    return entity.metadata_json?.companion ? { kind: 'npc', id, name, companion: true } : { kind: 'npc', id, name }
  }
  return isContainerType(entity.item_type) ? { kind: 'container', id, name } : null
}

function refId(entry: ItemRef): string {
  return String((typeof entry === 'string' ? entry : entry?.id) ?? '')
}

/** Item id -> everyone who holds it. */
export function collectItemHolders(sources: HolderSources): Map<string, ItemHolder[]> {
  const holders = new Map<string, ItemHolder[]>()
  const add = (holder: ItemHolder, itemIds: string[]): void => {
    for (const itemId of new Set(itemIds.filter(Boolean))) {
      holders.set(itemId, [...(holders.get(itemId) ?? []), holder])
    }
  }
  for (const character of sources.characters) {
    add({ kind: 'character', id: character.id, name: character.name || character.id }, [
      ...character.starting_inventory,
      ...Object.values(character.starting_equipment),
    ])
  }
  add(LIBRARY_KIT_HOLDER, [...sources.libraryKit.inventory, ...Object.values(sources.libraryKit.equipment)])
  for (const entity of sources.entities) {
    const holder = entityHolder(entity)
    if (holder) add(holder, (entity.inventory ?? []).map(refId))
  }
  return holders
}

export function isSameHolder(a: ItemHolder, b: ItemHolder): boolean {
  return a.kind === b.kind && a.id === b.id
}

function isPlayable(holder: ItemHolder): boolean {
  return holder.kind === 'character' || holder.kind === 'library-kit'
}

/**
 * The holders that lose the item when `target` gets it. Playable characters share items with
 * each other: only one of them is played, so each can start with the same item.
 */
export function holdersLosingItem(holders: ItemHolder[], target: ItemHolder): ItemHolder[] {
  return holders.filter((holder) => !isSameHolder(holder, target) && !(isPlayable(holder) && isPlayable(target)))
}

export function holderNames(holders: ItemHolder[]): string {
  return holders.map((holder) => holder.name).join(', ')
}

/** Filter value for items nobody holds. */
export const UNHELD = 'unheld'

const FILTER_GROUPS: { label: string; includes: (holder: ItemHolder) => boolean }[] = [
  { label: 'Protagonist', includes: isPlayable },
  { label: 'Companion', includes: (holder) => holder.kind === 'npc' && Boolean(holder.companion) },
  { label: 'NPC', includes: (holder) => holder.kind === 'npc' && !holder.companion },
  { label: 'Container', includes: (holder) => holder.kind === 'container' },
]

export function holderKey(holder: ItemHolder): string {
  return `${holder.kind}:${holder.id}`
}

/** Everyone who holds one of `itemIds`, with counts: protagonists, companions, NPCs, containers. */
export function holderFilterOptions(holders: Map<string, ItemHolder[]>, itemIds: string[]): { value: string; label: string }[] {
  const found = new Map<string, { holder: ItemHolder; count: number }>()
  let unheld = 0
  for (const itemId of itemIds) {
    const held = holders.get(itemId) ?? []
    if (!held.length) unheld += 1
    for (const holder of held) {
      const key = holderKey(holder)
      found.set(key, { holder, count: (found.get(key)?.count ?? 0) + 1 })
    }
  }
  const entries = [...found].sort(([, a], [, b]) => a.holder.name.localeCompare(b.holder.name))
  return [
    { value: '', label: 'Anyone or nobody' },
    ...FILTER_GROUPS.flatMap((group) =>
      entries
        .filter(([, { holder }]) => group.includes(holder))
        .map(([value, { holder, count }]) => ({ value, label: `${group.label}: ${holder.name} (${count})` })),
    ),
    { value: UNHELD, label: `Nobody (${unheld})` },
  ]
}

/** Whether an item with these holders passes the filter value ('' lets every item pass). */
export function isHeldBy(holders: ItemHolder[] | undefined, filter: string): boolean {
  if (!filter) return true
  if (filter === UNHELD) return !holders?.length
  return (holders ?? []).some((holder) => holderKey(holder) === filter)
}
