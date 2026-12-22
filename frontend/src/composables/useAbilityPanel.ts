import { computed, ref, type ComputedRef } from 'vue'
import type { DuelView, FighterInstance } from '@/types/cards'
import { canAttackOnPath, fighterAbilities, fightersWithAbility, type FighterAbility } from '@/utils/duelActions'

export interface AbilityPanel {
  /** The uids of the own fighters that shine: a click opens their abilities. */
  shining: ComputedRef<string[]>
  /** The fighter whose abilities are open. */
  fighter: ComputedRef<FighterInstance | null>
  abilities: ComputedRef<FighterAbility[]>
  /** Opens the panel of the fighter on `path`; false when it does not shine. */
  open: (path: number) => boolean
  close: () => void
}

/** What else the player is doing on the board. */
interface BoardState {
  /** Nothing can be chosen, or another move is going on. */
  resting: boolean
  /** A die is chosen, so a click on a fighter that can take it attacks. */
  attacking: boolean
}

/** The panel with the abilities of one own fighter, and which fighters offer it. */
export function useAbilityPanel(duel: () => DuelView, board: () => BoardState): AbilityPanel {
  const openUid = ref<string | null>(null)

  const fighters = computed(() => {
    const { resting, attacking } = board()
    if (resting) return []
    const { match, legal_actions: actions } = duel()
    const ready = fightersWithAbility(actions)
    return match.you.paths.filter(
      (item): item is FighterInstance =>
        item !== null && ready.includes(item.uid) && !(attacking && canAttackOnPath(actions, item.path)),
    )
  })
  const shining = computed(() => fighters.value.map((item) => item.uid))
  const fighter = computed(() => fighters.value.find((item) => item.uid === openUid.value) ?? null)
  const abilities = computed(() => (fighter.value ? fighterAbilities(duel(), fighter.value.uid) : []))

  function open(path: number): boolean {
    const found = fighters.value.find((item) => item.path === path)
    if (found) openUid.value = found.uid
    return Boolean(found)
  }

  function close(): void {
    openUid.value = null
  }

  return { shining, fighter, abilities, open, close }
}
