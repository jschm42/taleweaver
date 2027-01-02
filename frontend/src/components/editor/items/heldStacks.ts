/**
 * Item stacks seen from the place that holds them. The further places are stored on the item
 * (`metadata_json.stack.places`), but the editor sets them on the scene, container or NPC;
 * the server side is `entity_update/held_stacks.py`.
 */
import { canStack, normalizeItemStack, type ItemStackConfig } from '../../../composables/editor/useItemStackForm.ts'

export interface StackEntity {
  id?: string | null
  name?: string | null
  entity_type?: string | null
  item_type?: string | null
  current_scene_id?: string | null
  inventory?: (string | { id?: string } | null)[] | null
  metadata_json?: { stack?: unknown } | null
}

export interface HeldStackRow {
  item_id: string
  quantity: number
  hidden: boolean
  /** The item itself starts here, so it is moved rather than removed. */
  startsHere: boolean
}

export interface StackSpot {
  /** Scene, container or NPC; empty when only a character starts with the item or nobody has it. */
  holderId: string
  quantity: number
  hidden: boolean
}

const NO_SCENES = ['', 'INVENTORY']

function sameId(a: unknown, b: unknown): boolean {
  return String(a ?? '').toUpperCase() === String(b ?? '').toUpperCase()
}

/** The stack settings of an item, or null for a single thing. */
export function stackOf(entity: StackEntity): ItemStackConfig | null {
  return canStack(String(entity.item_type ?? '')) ? normalizeItemStack(entity.metadata_json?.stack) : null
}

export function stackItems<T extends StackEntity>(entities: T[]): T[] {
  return entities.filter((entity) => entity.id && String(entity.entity_type).toUpperCase() !== 'NPC' && stackOf(entity))
}

/** The NPC, container or scene where the item itself starts; empty when there is none. */
export function startPlace(item: StackEntity, entities: StackEntity[]): string {
  const holder = entities.find((entity) =>
    (entity.inventory ?? []).some((entry) => sameId(typeof entry === 'string' ? entry : entry?.id, item.id)),
  )
  if (holder?.id) return String(holder.id)
  const sceneId = String(item.current_scene_id ?? '')
  return NO_SCENES.includes(sceneId) ? '' : sceneId
}

/** What lies at one scene, container or NPC. */
export function stacksAt(holderId: string, entities: StackEntity[]): HeldStackRow[] {
  const rows: HeldStackRow[] = []
  for (const item of stackItems(entities)) {
    const stack = stackOf(item) as ItemStackConfig
    const startsHere = sameId(startPlace(item, entities), holderId)
    const place = stack.places.find((entry) => sameId(entry.at, holderId))
    if (!startsHere && !place) continue
    rows.push({
      item_id: String(item.id),
      quantity: (startsHere ? stack.quantity : 0) + (place?.quantity ?? 0),
      hidden: !startsHere && Boolean(place?.hidden),
      startsHere,
    })
  }
  return rows
}

/** Every place of one stack item, its own start first. */
export function stackSpots(itemId: string, entities: StackEntity[]): StackSpot[] {
  const item = entities.find((entity) => sameId(entity.id, itemId))
  const stack = item ? stackOf(item) : null
  if (!item || !stack) return []
  const start = { holderId: startPlace(item, entities), quantity: stack.quantity, hidden: false }
  return [start, ...stack.places.map((place) => ({ holderId: place.at, quantity: place.quantity, hidden: place.hidden }))]
}

/** The request body: rows without an item are left out. */
export function heldStacksPayload(rows: HeldStackRow[]): Pick<HeldStackRow, 'item_id' | 'quantity' | 'hidden'>[] {
  return rows.filter((row) => row.item_id).map(({ item_id, quantity, hidden }) => ({ item_id, quantity, hidden }))
}
