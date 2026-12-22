import { computed, ref, watch, type ComputedRef, type Ref } from 'vue'
import type { CardDefinition, DuelAction, DuelSide, DuelView } from '@/types/cards'
import type { FighterAbility } from '@/utils/duelActions'
import {
  cardMove,
  isImmediate,
  moveAction,
  movePlaces,
  moveStep,
  moveSeals,
  toggleMoveDie,
  withSeal,
  type BoardPlace,
  type MoveStep,
  type PendingMove,
  type SealPlace,
} from '@/utils/duelMoves'

export interface DuelMove {
  pending: Ref<PendingMove | null>
  step: ComputedRef<MoveStep | null>
  /** The paths and fighters that glow. */
  places: ComputedRef<BoardPlace[]>
  /** The seals that glow: own ones that can make room, or enemy ones to break. */
  seals: ComputedRef<SealPlace[]>
  playCard: (handIndex: number, card: CardDefinition) => void
  useAbility: (offer: FighterAbility, die?: number | null) => void
  toggleDie: (index: number) => void
  /** Answers the current step with a place on the board; false when it is no answer. */
  choosePlace: (side: DuelSide, path: number) => boolean
  /** Answers the current step with a seal; false when it is no answer. */
  chooseSeal: (side: DuelSide, uid: string) => boolean
  confirm: () => void
  cancel: () => void
}

/** The move the player is putting together; `submit` gets it once every choice is made. */
export function useDuelMove(duel: () => DuelView, submit: (action: DuelAction) => void): DuelMove {
  const pending = ref<PendingMove | null>(null)
  const step = computed(() => (pending.value ? moveStep(pending.value) : null))
  const places = computed(() => (pending.value ? movePlaces(pending.value) : []))
  const seals = computed(() => {
    const asked = step.value === 'replace' || step.value === 'break'
    return pending.value && asked ? moveSeals(pending.value) : []
  })

  function cancel(): void {
    pending.value = null
  }

  function finish(move: PendingMove, target?: BoardPlace): void {
    const action = moveAction(move, target)
    if (!action) return
    cancel()
    submit(action)
  }

  /** Goes on after a choice on the board; the last one completes the move. */
  function advance(move: PendingMove): void {
    if (moveStep(move) === 'confirm') finish(move)
    else pending.value = move
  }

  function start(move: PendingMove): void {
    pending.value = move
    if (isImmediate(move)) finish(move)
  }

  function playCard(handIndex: number, card: CardDefinition): void {
    if (pending.value?.handIndex === handIndex) {
      cancel()
      return
    }
    const move = cardMove(duel().legal_actions, handIndex, card.name)
    if (move) start(move)
  }

  /** `die` is a die the player chose beforehand. */
  function useAbility(offer: FighterAbility, die: number | null = null): void {
    if (offer.actions.length === 0) return
    const { diceCost, diceOptions } = offer
    const chosen = die !== null && diceOptions.includes(die) ? [die] : []
    const move: PendingMove = {
      handIndex: null,
      label: offer.fighterName,
      text: offer.text,
      ability: offer.ability,
      candidates: offer.actions,
      diceCount: diceCost,
      diceOptions,
      // Nothing to choose when every fitting die is needed.
      picked: diceOptions.length === diceCost ? [...diceOptions] : chosen,
      path: null,
      replaceUid: null,
      breakUid: null,
    }
    if (diceOptions.length === diceCost && moveStep(move) === 'confirm') finish(move)
    else start(move)
  }

  function toggleDie(index: number): void {
    if (pending.value) pending.value = toggleMoveDie(pending.value, index)
  }

  function choosePlace(side: DuelSide, path: number): boolean {
    const move = pending.value
    if (!move || !places.value.some((place) => place.side === side && place.path === path)) return false
    if (step.value === 'target') {
      finish(move, { side, path })
      return true
    }
    advance({ ...move, path })
    return true
  }

  function chooseSeal(side: DuelSide, uid: string): boolean {
    const seal = seals.value.find((item) => item.side === side && item.uid === uid)
    if (!pending.value || !seal) return false
    advance(withSeal(pending.value, seal))
    return true
  }

  function confirm(): void {
    if (pending.value && step.value === 'confirm') finish(pending.value)
  }

  // Any move, and the end of the turn, changes what is possible.
  watch(() => duel().match.log.length, cancel)

  return {
    pending, step, places, seals, playCard, useAbility, toggleDie, choosePlace, chooseSeal, confirm, cancel,
  }
}
