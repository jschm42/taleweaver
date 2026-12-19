/** What the board plays when a duel is opened for the first time. */
import type { DuelLogEntry } from '@/types/cards'

const TURN_UPKEEP = new Set(['turn_start', 'roll', 'banter'])

/**
 * The events to play on a new duel: the opponent's opening line and, when the opponent goes
 * first, its whole first turn. Empty as soon as the player has made a move.
 */
export function openingEvents(log: DuelLogEntry[]): DuelLogEntry[] {
  const playerTurn = log.findIndex((entry) => entry.kind === 'turn_start' && entry.side === 'player')
  if (playerTurn < 0) return []
  const isNew = log.slice(playerTurn).every((entry) => TURN_UPKEEP.has(entry.kind))
  if (!isNew) return []
  const firstTurn = log.findIndex((entry) => entry.kind === 'turn_start')
  return firstTurn < playerTurn ? log.slice(firstTurn) : log.filter((entry) => entry.kind === 'banter')
}
