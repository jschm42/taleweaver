/** What the server allows right now; the client never repeats the duel rules. */
import type { AbilityBlock, DuelAction, DuelView } from '@/types/cards'
import { describeAbility } from '@/utils/cardGlossary'

export interface SacrificeOffer {
  key: string
  fighterName: string
  diceCost: number
  /** One legal action per possible target. */
  actions: DuelAction[]
  /** The effect in words, e.g. "Sacrifice 2 dice: deal 4 damage to the opposite fighter." */
  text: string
}

export function canAttackOnPath(actions: DuelAction[], path: number): boolean {
  return actions.some((action) => action.kind === 'assign_die_attack' && action.path === path)
}

/** Puts the fighter on `path` into a block, or takes it out again; null when it cannot now. */
export function stanceAction(actions: DuelAction[], path: number): DuelAction | null {
  return (
    actions.find((action) => (action.kind === 'block' || action.kind === 'stop_block') && action.path === path) ?? null
  )
}

/** False when only blocks, rerolls, trades and the end of the turn remain: then the turn is played out. */
export function hasMovesLeft(actions: DuelAction[]): boolean {
  const idle: DuelAction['kind'][] = ['end_turn', 'concede', 'reroll_die', 'trade_die_ember', 'block', 'stop_block']
  return actions.some((action) => !idle.includes(action.kind))
}

export interface DieAbilityOffer {
  key: string
  label: string
  /** The effect in words, with its die condition. */
  text: string
  fighterName: string
  /** One legal action per possible target; empty while the die does not meet the condition. */
  actions: DuelAction[]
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
      const actions = duel.legal_actions.filter(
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
          fighterName: fighter.name,
          actions,
        },
      ]
    })
  })
}

/** The sacrifice abilities the player can pay for now. */
export function sacrificeOffers(duel: Pick<DuelView, 'match' | 'legal_actions'>): SacrificeOffer[] {
  const offers = new Map<string, SacrificeOffer>()
  for (const action of duel.legal_actions) {
    if (action.kind !== 'sacrifice_dice' || action.ability_index == null) continue
    const key = `${action.fighter_uid}-${action.ability_index}`
    const known = offers.get(key)
    if (known) {
      known.actions.push(action)
      continue
    }
    const fighter = duel.match.you.paths.find((item) => item?.uid === action.fighter_uid)
    const ability = fighter && duel.match.card_catalog[fighter.card_id]?.abilities[action.ability_index]
    if (!fighter || !ability) continue
    offers.set(key, {
      key,
      fighterName: fighter.name,
      diceCost: ability.dice_cost ?? 1,
      actions: [action],
      text: describeAbility(ability).description,
    })
  }
  return [...offers.values()]
}
