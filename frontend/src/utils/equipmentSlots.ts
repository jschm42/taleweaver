/**
 * Equipment slot names, mirrored from `backend/engine/rules/equipment_slots.py`.
 * Characters have the slots in `EQUIPMENT_SLOT_KEYS`; items name the slots they fit in
 * `wearable_slots`, where older adventures used aliases such as `Finger` or `Wrist`.
 */

export const EQUIPMENT_SLOT_KEYS = [
  'Head',
  'Neck',
  'Chest',
  'Back',
  'Arms',
  'Hands',
  'Waist',
  'Legs',
  'Feet',
  'Ring_1',
  'Ring_2',
  'MainHand',
  'OffHand',
] as const

/** Slots an item can name in the item editor; `Ring` fits either ring slot. */
export const ITEM_SLOTS = ['Head', 'Neck', 'Chest', 'Back', 'Arms', 'Hands', 'Waist', 'Legs', 'Feet', 'Ring', 'MainHand', 'OffHand'] as const

const RING_SLOTS = ['Ring_1', 'Ring_2']

const ALIASES: Record<string, string[]> = {
  ring: RING_SLOTS,
  rings: RING_SLOTS,
  finger: RING_SLOTS,
  fingers: RING_SLOTS,
  ring1: ['Ring_1'],
  ring2: ['Ring_2'],
  wrist: ['Arms'],
  wrists: ['Arms'],
  arm: ['Arms'],
  hand: ['Hands'],
  belt: ['Waist'],
  cloak: ['Back'],
  main_hand: ['MainHand'],
  weapon: ['MainHand'],
  off_hand: ['OffHand'],
  shield: ['OffHand'],
  amulet: ['Neck'],
}

/** The character slots a slot name stands for (`Finger` -> both ring slots); empty when unknown. */
export function slotCandidates(raw: unknown): string[] {
  const text = String(raw ?? '').trim().toLowerCase()
  if (!text) return []
  const exact = EQUIPMENT_SLOT_KEYS.find((slot) => slot.toLowerCase() === text)
  if (exact) return [exact]
  return ALIASES[text] ?? ALIASES[text.replace(/\s+/g, '')] ?? []
}

/** The item editor's name for a stored slot (`Finger` -> `Ring`, `Wrist` -> `Arms`). */
export function itemSlotName(raw: unknown): string {
  const candidates = slotCandidates(raw)
  if (candidates.length === 0) return String(raw ?? '')
  return candidates.every((slot) => RING_SLOTS.includes(slot)) ? 'Ring' : candidates[0]
}

/** True when a slot name of an item (`wearable_slots` entry or `slot`) fits the character slot. */
export function slotNameFits(raw: unknown, slot: string): boolean {
  const candidates = slotCandidates(raw)
  if (candidates.includes(slot)) return true
  // A ring fits either ring slot, whichever one its data names.
  return RING_SLOTS.includes(slot) && candidates.some((c) => RING_SLOTS.includes(c))
}
