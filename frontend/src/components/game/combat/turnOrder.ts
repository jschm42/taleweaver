import type { CombatLogEntry, CombatState, InitiativeEntry } from '@/types'

/** What the initiative track shows; during playback it matches the stage, not the server state. */
export interface TurnOrder {
  order: InitiativeEntry[]
  round: number
  activeId: string | null
  /** Slots before this index have already acted. */
  turnIndex: number
  /** Combatants whose exit (knock-out, flight, going down) has not been fully shown yet. */
  leavingIds: ReadonlySet<string>
}

/** Turn order once every log entry has been shown. */
export function settledTurnOrder(combat: CombatState): TurnOrder {
  return {
    order: combat.initiative ?? [],
    round: combat.round,
    activeId: combat.active ? (combat.active_actor ?? null) : null,
    turnIndex: combat.turn_index ?? 0,
    leavingIds: new Set(),
  }
}

function lastIndex(entries: CombatLogEntry[], test: (entry: CombatLogEntry) => boolean): number {
  for (let i = entries.length - 1; i >= 0; i -= 1) {
    if (test(entries[i])) return i
  }
  return -1
}

/** Combatants that leave the fight in these entries; a companion goes down by losing its last HP. */
function leavingIn(entries: CombatLogEntry[], combat: CombatState): Set<string> {
  const downed = new Set((combat.party ?? []).filter((m) => m.downed).map((m) => m.id))
  const ids = new Set<string>()
  for (const { data } of entries) {
    if ((data?.kind === 'defeat' || data?.kind === 'fled') && data.entity) ids.add(data.entity)
    for (const effect of data?.effects ?? []) {
      if (effect.stat === 'hp' && effect.delta < 0 && downed.has(effect.entity)) ids.add(effect.entity)
    }
  }
  return ids
}

/**
 * Turn order while log entries are still being played. The server has usually rolled the next
 * round already, without the combatants just beaten, so the order comes from the last
 * initiative roll the player has seen.
 *
 * @param revealed number of log entries shown, including the one playing
 * @param playing whether the last revealed entry is still being animated
 */
export function playbackTurnOrder(combat: CombatState, revealed: number, playing: boolean): TurnOrder {
  const log = combat.log ?? []
  const shown = log.slice(0, revealed)
  const settled = settledTurnOrder(combat)
  const leavingIds = leavingIn(log.slice(Math.max(0, playing ? revealed - 1 : revealed)), combat)
  const rollIndex = lastIndex(shown, (e) => e.data?.kind === 'initiative' && !!e.data.order?.length)
  if (rollIndex < 0) return { ...settled, leavingIds }

  const roll = shown[rollIndex].data
  const order = roll?.order ?? []
  const actions = shown.slice(rollIndex + 1)
  const lastAction = lastIndex(actions, (e) => e.data?.kind !== 'banter' && order.some((o) => o.id === e.data?.actor))
  const activeId = actions[lastAction]?.data?.actor ?? order[0].id
  return {
    order,
    round: roll?.round ?? combat.round,
    activeId,
    turnIndex: order.findIndex((o) => o.id === activeId),
    leavingIds,
  }
}
