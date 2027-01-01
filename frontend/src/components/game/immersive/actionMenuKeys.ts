/**
 * Keyboard access to the play view's action bar: one key shows or hides it, the digits open its
 * cards while it is shown.
 */
export const ACTION_MENU_SHORTCUT = 'A'

/** Digits in the order of the cards: `1`-`9`, then `0` for a tenth card. */
const SLOT_DIGITS = '1234567890'

export interface ActionMenuKeyEvent {
  key: string
  code?: string
  altKey: boolean
  ctrlKey: boolean
  metaKey: boolean
  shiftKey: boolean
  repeat?: boolean
}

export interface ActionMenuKeyState {
  /** The bar was opened with its key. */
  pinned: boolean
  /** The bar is on screen because the mouse is over it. */
  hovered: boolean
  /** A text field has focus. */
  typing: boolean
}

export type ActionMenuKey =
  | { type: 'toggle' }
  | { type: 'close' }
  | { type: 'slot'; index: number }
  /** The player goes on typing: put the bar away and leave the key to the text field. */
  | { type: 'typed' }

/** The digit shown on a card, or null when there are more cards than digits. */
export function slotKey(index: number): string | null {
  return SLOT_DIGITS[index] ?? null
}

/** Card index of a digit key. The physical key counts too: some layouts need Shift for digits. */
function slotOf(event: ActionMenuKeyEvent): number | null {
  const digit = /^[0-9]$/.test(event.key) ? event.key : event.code?.match(/^Digit([0-9])$/)?.[1]
  return digit ? SLOT_DIGITS.indexOf(digit) : null
}

function isToggle(event: ActionMenuKeyEvent, typing: boolean): boolean {
  if (event.shiftKey) return false
  // Alt+letter types special characters on some layouts, so Alt reads the physical key.
  if (event.altKey) return event.code === `Key${ACTION_MENU_SHORTCUT}` || event.key.toUpperCase() === ACTION_MENU_SHORTCUT
  return !typing && event.key.toUpperCase() === ACTION_MENU_SHORTCUT
}

/**
 * What a key press means for the action bar, or null. In a text field digits belong to the text
 * unless the player opened the bar with its key; the mouse resting on the bar is not enough.
 */
export function resolveActionMenuKey(event: ActionMenuKeyEvent, state: ActionMenuKeyState): ActionMenuKey | null {
  if (event.ctrlKey || event.metaKey || event.repeat) return null
  if (isToggle(event, state.typing)) return { type: 'toggle' }
  if (event.altKey) return null
  if (state.pinned && event.key === 'Escape') return { type: 'close' }

  const slot = slotOf(event)
  if (slot !== null && (state.pinned || (state.hovered && !state.typing))) return { type: 'slot', index: slot }
  if (state.pinned && state.typing && event.key.length === 1) return { type: 'typed' }
  return null
}
