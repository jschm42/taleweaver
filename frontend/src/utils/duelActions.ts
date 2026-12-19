/** What the server allows right now; the client never repeats the duel rules. */
import type { DuelAction, DuelView } from '@/types/cards'
import { describeAbility } from '@/utils/cardGlossary'

export interface SacrificeOffer {
  key: string
  fighterUid: string
  fighterName: string
  abilityIndex: number
  diceCost: number
  /** The effect in words, e.g. "Sacrifice 2 dice: deal 4 damage to the opposite fighter." */
  text: string
}

export function canAttackOnPath(actions: DuelAction[], path: number): boolean {
  return actions.some((action) => action.kind === 'assign_die_attack' && action.path === path)
}

/** The sacrifice abilities the player can pay for now. */
export function sacrificeOffers(duel: Pick<DuelView, 'match' | 'legal_actions'>): SacrificeOffer[] {
  return duel.legal_actions.flatMap((action) => {
    if (action.kind !== 'sacrifice_dice' || action.ability_index === undefined) return []
    const fighter = duel.match.you.paths.find((item) => item?.uid === action.fighter_uid)
    const ability = fighter && duel.match.card_catalog[fighter.card_id]?.abilities[action.ability_index]
    if (!fighter || !ability) return []
    return [
      {
        key: `${fighter.uid}-${action.ability_index}`,
        fighterUid: fighter.uid,
        fighterName: fighter.name,
        abilityIndex: action.ability_index,
        diceCost: ability.dice_cost ?? 1,
        text: describeAbility(ability).description,
      },
    ]
  })
}
