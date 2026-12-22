/** A move the player completes step by step: pay dice, choose a path, choose seals, choose a target. */
import type { AbilityBlock, DuelAction, DuelSide } from '@/types/cards'

export interface BoardPlace {
  side: DuelSide
  path: number
}

export interface PendingMove {
  /** The card in hand this move plays, to mark it there. */
  handIndex: number | null
  /** What the move is about, e.g. the card's name. */
  label: string
  /** The effect in words, for moves that are not a card in hand. */
  text: string
  /** The ability that is used; null for a card in hand. */
  ability: AbilityBlock | null
  /** Every legal action that this move can become; they differ in path, seals and target. */
  candidates: DuelAction[]
  diceCount: number
  diceOptions: number[]
  picked: number[]
  path: number | null
  /** The seal that makes room for the new one. */
  replaceUid: string | null
  /** The enemy seal the move breaks. */
  breakUid: string | null
}

/** A seal slot that answers the current step. */
export interface SealPlace {
  side: DuelSide
  uid: string
}

export type MoveStep = 'dice' | 'path' | 'replace' | 'break' | 'target' | 'confirm'

/** True when every fitting die has an action of its own, instead of a list of dice to pay. */
export function usesOneDie(move: PendingMove): boolean {
  return move.candidates.some((action) => action.die_index != null)
}

/** The legal actions that are left after the choices made so far. */
function remaining(move: PendingMove): DuelAction[] {
  const die = usesOneDie(move) ? move.picked[0] : undefined
  return move.candidates.filter(
    (action) =>
      (die === undefined || action.die_index === die) &&
      (move.path === null || action.path === move.path) &&
      (move.replaceUid === null || action.replace_uid === move.replaceUid) &&
      (move.breakUid === null || action.target_seal === move.breakUid),
  )
}

function needsPath(move: PendingMove): boolean {
  return move.path === null && move.candidates.some((action) => action.path != null)
}

function unique(uids: (string | null | undefined)[]): string[] {
  return [...new Set(uids.filter((uid): uid is string => Boolean(uid)))]
}

/** The seals to choose from: first an own one that makes room, then an enemy one to break. */
export function moveSeals(move: PendingMove): SealPlace[] {
  const replaceable = move.replaceUid === null ? unique(move.candidates.map((action) => action.replace_uid)) : []
  if (replaceable.length > 0) return replaceable.map((uid) => ({ side: 'player', uid }))
  const breakable = move.breakUid === null ? unique(move.candidates.map((action) => action.target_seal)) : []
  return breakable.map((uid) => ({ side: 'opponent', uid }))
}

/** The move with one of `moveSeals` chosen. */
export function withSeal(move: PendingMove, seal: SealPlace): PendingMove {
  return seal.side === 'player' ? { ...move, replaceUid: seal.uid } : { ...move, breakUid: seal.uid }
}

export function moveStep(move: PendingMove): MoveStep {
  if (move.picked.length < move.diceCount) return 'dice'
  if (needsPath(move)) return 'path'
  const seals = moveSeals(move)
  if (seals.length > 0) return seals[0].side === 'player' ? 'replace' : 'break'
  return remaining(move).some((action) => action.target_path != null) ? 'target' : 'confirm'
}

/** The places on the board that answer the current step. */
export function movePlaces(move: PendingMove): BoardPlace[] {
  const step = moveStep(move)
  if (step === 'path') {
    const paths = new Set(move.candidates.flatMap((action) => (action.path == null ? [] : [action.path])))
    return [...paths].map((path) => ({ side: 'player', path }))
  }
  if (step !== 'target') return []
  return remaining(move).flatMap((action) =>
    action.target_path != null && action.target_side ? [{ side: action.target_side, path: action.target_path }] : [],
  )
}

/** Adds or removes a die; with all dice chosen, a new one replaces the first. */
export function toggleMoveDie(move: PendingMove, die: number): PendingMove {
  if (!move.diceOptions.includes(die)) return move
  if (move.picked.includes(die)) return { ...move, picked: move.picked.filter((index) => index !== die) }
  const kept = move.picked.length < move.diceCount ? move.picked : move.picked.slice(1)
  return { ...move, picked: [...kept, die] }
}

/** The action for the server once every choice is made. */
export function moveAction(move: PendingMove, target?: BoardPlace): DuelAction | null {
  const action = remaining(move).find(
    (item) => !target || (item.target_side === target.side && item.target_path === target.path),
  )
  if (!action || move.picked.length < move.diceCount) return null
  const { dice_options: _options, ...sent } = action
  return move.diceCount > 0 && !usesOneDie(move) ? { ...sent, dice: [...move.picked] } : sent
}

/** True when nothing is left to choose, so the move is played at once. */
export function isImmediate(move: PendingMove): boolean {
  return move.diceCount === 0 && !needsPath(move) && moveSeals(move).length === 0 && remaining(move).length === 1
}

/** The move that plays a card from the hand; its cheapest dice are chosen beforehand. */
export function cardMove(actions: DuelAction[], handIndex: number, name: string): PendingMove | null {
  const candidates = actions.filter((action) => action.kind === 'play_card' && action.hand_index === handIndex)
  if (candidates.length === 0) return null
  const picked = candidates[0].dice ?? []
  return {
    handIndex,
    label: name,
    text: '',
    ability: null,
    candidates,
    diceCount: picked.length,
    diceOptions: candidates[0].dice_options ?? [],
    picked: [...picked],
    path: null,
    replaceUid: null,
    breakUid: null,
  }
}

/** The hand positions of the cards that can be played now. */
export function playableCards(actions: DuelAction[]): number[] {
  const indexes = actions.flatMap((action) =>
    action.kind === 'play_card' && action.hand_index != null ? [action.hand_index] : [],
  )
  return [...new Set(indexes)]
}
