import type { CharacterSheet } from '@/types'
import { slotCandidates } from '@/utils/equipmentSlots'

/**
 * Optimistic equip/unequip on the character sheet, applied by the sheet's owner right before
 * the `/equip` or `/unequip` command goes out; the next sheet refresh replaces it.
 */

/** The slot an inventory item goes to: a free wearable slot, its own slot, else by type. */
export function resolveSheetItemSlot(sheet: CharacterSheet | null | undefined, item: any): string {
  const named: unknown[] = Array.isArray(item.wearable_slots) ? item.wearable_slots : [item.wearable_slots]
  // Older slot names (Finger, Wrist, ...) map to the character's slots, as on the server.
  const wearables = [...new Set(named.flatMap((name) => slotCandidates(name)))]
  if (wearables.length > 0) {
    const eq = sheet?.equipment || {}
    return wearables.find((s) => !eq[s]) ?? wearables[0]
  }
  const ownSlot = slotCandidates(item.slot)[0]
  if (ownSlot) return ownSlot
  const itemType = String(item.item_type || item.metadata_json?.item_type || '').toUpperCase()
  if (itemType === 'WEAPON') return 'MainHand'
  return 'Hands'
}

const matchesName = (item: any, name: string): boolean =>
  !!item &&
  (String(item.name || '').toLowerCase() === name.toLowerCase() ||
    String(item.id || '').toLowerCase() === name.toLowerCase())

/** Moves the named carried item into its slot; a previously equipped item goes back to the inventory. */
export function applyOptimisticEquip(sheet: CharacterSheet | null | undefined, name: string, slot?: string): void {
  if (!sheet) return
  const inv = sheet.inventory || []
  const idx = inv.findIndex((i: any) => matchesName(i, name))
  if (idx === -1) return
  const item = inv[idx]
  const targetSlot = slot || resolveSheetItemSlot(sheet, item)
  if (!sheet.equipment) sheet.equipment = {}
  const oldEquipped = sheet.equipment[targetSlot]
  inv.splice(idx, 1)
  if (oldEquipped) {
    inv.push(oldEquipped)
  }
  sheet.equipment[targetSlot] = item
}

/** Moves the item of a slot (or the equipped item with that name) back to the inventory. */
export function applyOptimisticUnequip(sheet: CharacterSheet | null | undefined, slot: string): void {
  if (!sheet || !sheet.equipment) return
  const equipment = sheet.equipment
  let targetSlot = slot
  if (!equipment[targetSlot]) {
    const found = Object.keys(equipment).find((s) => matchesName(equipment[s], slot))
    if (found) targetSlot = found
  }
  const item = equipment[targetSlot]
  if (!item) return
  equipment[targetSlot] = null
  if (!sheet.inventory) sheet.inventory = []
  sheet.inventory.push(item)
}
