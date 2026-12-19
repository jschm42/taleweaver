import { computed, ref, watch, type ComputedRef, type Ref } from 'vue'
import type { DuelAction, DuelView } from '@/types/cards'
import { sacrificeOffers, type SacrificeOffer } from '@/utils/duelActions'

export interface DuelSacrifice {
  offers: ComputedRef<SacrificeOffer[]>
  /** The ability the player is choosing dice for. */
  active: ComputedRef<SacrificeOffer | null>
  picked: Ref<number[]>
  ready: ComputedRef<boolean>
  start: (offer: SacrificeOffer) => void
  toggleDie: (index: number) => void
  cancel: () => void
  action: () => DuelAction | null
}

/** Choosing the dice that a fighter's sacrifice ability costs. */
export function useDuelSacrifice(duel: () => DuelView): DuelSacrifice {
  const activeKey = ref<string | null>(null)
  const picked = ref<number[]>([])
  const offers = computed(() => sacrificeOffers(duel()))
  const active = computed(() => offers.value.find((offer) => offer.key === activeKey.value) ?? null)
  const ready = computed(() => active.value !== null && picked.value.length === active.value.diceCost)

  function cancel(): void {
    activeKey.value = null
    picked.value = []
  }

  function start(offer: SacrificeOffer): void {
    activeKey.value = offer.key
    const unused = duel().match.you.rolled_dice.flatMap((die, index) => (die.assigned_to ? [] : [index]))
    // Nothing to choose when every remaining die is needed.
    picked.value = unused.length === offer.diceCost ? unused : []
  }

  function toggleDie(index: number): void {
    if (!active.value) return
    if (picked.value.includes(index)) {
      picked.value = picked.value.filter((item) => item !== index)
      return
    }
    if (picked.value.length < active.value.diceCost) picked.value = [...picked.value, index]
  }

  function action(): DuelAction | null {
    if (!active.value || !ready.value) return null
    return {
      kind: 'sacrifice_dice',
      fighter_uid: active.value.fighterUid,
      ability_index: active.value.abilityIndex,
      dice: [...picked.value],
    }
  }

  // Any move, and the end of the turn, changes the dice.
  watch(() => duel().match.log.length, cancel)

  return { offers, active, picked, ready, start, toggleDie, cancel, action }
}
