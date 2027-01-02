/**
 * Pure helpers for item stacks: one item with a quantity (coins, arrows, potions).
 */

export interface ItemStackView {
  quantity: number
  /** Most the protagonist can carry, 0 = no limit. */
  max: number
}

const toCount = (raw: unknown): number => {
  const parsed = Math.trunc(Number(raw))
  return Number.isFinite(parsed) ? Math.max(0, parsed) : 0
}

export function itemStackOf(item: unknown): ItemStackView | null {
  if (!item || typeof item !== 'object') return null
  const raw = (item as Record<string, unknown>).stack
  if (!raw || typeof raw !== 'object') return null
  const stack = raw as Record<string, unknown>
  return { quantity: toCount(stack.quantity), max: toCount(stack.max) }
}

/** Pieces an item stands for: the quantity of a stack, otherwise 1. */
export function itemQuantity(item: unknown): number {
  return itemStackOf(item)?.quantity ?? 1
}

/** Badge text of a stack tile (`×12`), empty for single items. */
export function stackBadge(item: unknown): string {
  const stack = itemStackOf(item)
  return stack ? `×${stack.quantity}` : ''
}

/** Tooltip text: `12`, or `12 / 99` with a carry limit. */
export function formatStackFull(item: unknown): string {
  const stack = itemStackOf(item)
  if (!stack) return ''
  return stack.max ? `${stack.quantity} / ${stack.max}` : String(stack.quantity)
}

/** Reference to a part of a stack in a player command: `COINS*5`. */
export function stackReference(itemId: string, amount: number): string {
  return `${itemId}*${amount}`
}
