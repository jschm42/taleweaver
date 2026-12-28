/**
 * Closed exits (opening hours, "NPC present" access): what the map API reports as `closed` on an
 * edge. Closed is not locked: there is nothing to solve, the player comes back later. Only the
 * way from `closed.from` is closed, the way back stays open (docs/specs/exit_access.md).
 */

export interface ExitClosure {
  /** Scene the closed way starts in. */
  from: string
  /** What the player is told, e.g. "The shutters are down." */
  text: string
  /** "08:00", or '' when no opening time is known. */
  opens_at: string
  /** Weekday ("MON") when it opens later than tomorrow, else ''. */
  opens_day: string
}

/** The closure for the way out of a scene, or null when that way is open. */
export function closureFrom(closed: ExitClosure | null | undefined, sceneId: string): ExitClosure | null {
  if (!closed) return null
  return closed.from.toUpperCase() === sceneId.toUpperCase() ? closed : null
}

/** "Opens 08:00", "Opens Mon 08:00" or "Closed" when no opening time is known (tile badge). */
export function openingLabel(closed: ExitClosure): string {
  if (!closed.opens_at) return 'Closed'
  const day = closed.opens_day ? `${closed.opens_day.charAt(0)}${closed.opens_day.slice(1).toLowerCase()} ` : ''
  return `Opens ${day}${closed.opens_at}`
}

/** "Closed", "Closed, opens 08:00" or "Closed, opens Mon 08:00". */
export function closureLabel(closed: ExitClosure): string {
  return closed.opens_at ? `Closed, ${openingLabel(closed).replace('Opens', 'opens')}` : 'Closed'
}
