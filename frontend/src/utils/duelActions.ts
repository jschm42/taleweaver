/** What the server allows right now; the client never repeats the duel rules. */
import type { AbilityBlock, DuelAction, DuelView } from '@/types/cards'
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

export interface DieAbilityOffer {
  key: string
  label: string
  /** The effect in words, with its die condition. */
  text: string
  /** Null while the chosen die does not meet the condition or the Ember is missing. */
  action: DuelAction | null
}

function dieCondition(ability: AbilityBlock): string {
  const value = ability.die_min ? `${ability.die_min}+` : ability.die_exact ? `=${ability.die_exact}` : ''
  return [value, ability.pair ? 'pair' : ''].filter(Boolean).join(', ') || 'any'
}

/** The die abilities of the player's fighters for one die; a star takes the value that works best. */
export function dieAbilityOffers(
  duel: Pick<DuelView, 'match' | 'legal_actions'>,
  dieIndex: number,
): DieAbilityOffer[] {
  return duel.match.you.paths.flatMap((fighter) => {
    const abilities = fighter ? (duel.match.card_catalog[fighter.card_id]?.abilities ?? []) : []
    return abilities.flatMap((ability, index) => {
      if (!fighter || ability.trigger !== 'ON_DIE_ASSIGNED') return []
      const action = duel.legal_actions.find(
        (item) =>
          item.kind === 'assign_die_ability' &&
          item.die_index === dieIndex &&
          item.fighter_uid === fighter.uid &&
          item.ability_index === index,
      )
      return [
        {
          key: `${fighter.uid}-${index}`,
          label: `${fighter.name} (${dieCondition(ability)} → ${ability.effect.toLowerCase()} ${ability.amount})`,
          text: describeAbility(ability).description,
          action: action ?? null,
        },
      ]
    })
  })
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
