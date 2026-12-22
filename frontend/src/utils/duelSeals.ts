/** The seals of one side, rebuilt from the duel log so they change in step with the animations. */
import type { DuelLogEntry, DuelSide } from '@/types/cards'

/** Seal slots per side; the server enforces it (`MAX_SEALS`). */
export const SEAL_SLOTS = 3

export interface LoggedSeal {
  uid: string
  cardId: string
  name: string
  /** Null for a permanent seal. */
  turnsLeft: number | null
}

const GONE = new Set(['seal_expire', 'seal_replace', 'seal_break'])

function sealFrom(entry: DuelLogEntry): LoggedSeal {
  const { uid, card_id, card_name, remaining_turns } = entry.meta
  return {
    uid: String(uid),
    cardId: String(card_id),
    name: String(card_name),
    turnsLeft: typeof remaining_turns === 'number' ? remaining_turns : null,
  }
}

export function sealsFromLog(log: DuelLogEntry[], side: DuelSide): LoggedSeal[] {
  let seals: LoggedSeal[] = []
  // A replaced seal leaves its slot to the next one that is played.
  let freedSlot: number | null = null
  for (const entry of log) {
    const own = entry.meta.side === side
    if (entry.kind === 'turn_start' && !own) {
      // The other side's turn begins after this side's seals were counted down.
      seals = seals.map((seal) => (seal.turnsLeft === null ? seal : { ...seal, turnsLeft: seal.turnsLeft - 1 }))
    }
    if (!own) continue
    if (GONE.has(entry.kind)) {
      const slot = seals.findIndex((seal) => seal.uid === entry.meta.uid)
      if (entry.kind === 'seal_replace') freedSlot = slot
      seals = seals.filter((seal) => seal.uid !== entry.meta.uid)
    }
    if (entry.kind === 'play' && entry.meta.card_kind === 'SEAL') {
      const slot: number = freedSlot === null || freedSlot < 0 ? seals.length : freedSlot
      seals = [...seals.slice(0, slot), sealFrom(entry), ...seals.slice(slot)]
      freedSlot = null
    }
  }
  return seals
}

/** "2 turns left", for previews and screen readers. */
export function sealDuration(turnsLeft: number | null): string {
  if (turnsLeft === null) return 'Permanent'
  return turnsLeft === 1 ? '1 turn left' : `${turnsLeft} turns left`
}
