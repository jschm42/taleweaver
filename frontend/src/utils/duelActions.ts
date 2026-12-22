/** What the server allows right now; the client never repeats the duel rules. */
import type { AbilityBlock, DuelAction, DuelView } from '@/types/cards'
import { describeAbility } from '@/utils/cardGlossary'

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

/** An ability of an own fighter, as the ability panel lists it. */
export interface FighterAbility {
  key: string
  fighterName: string
  ability: AbilityBlock
  /** The effect in words, e.g. "Sacrifice 2 dice: deal 4 damage to the opposite fighter." */
  text: string
  /** False for abilities that work on their own. */
  activatable: boolean
  /** How many dice it takes; 0 for abilities that work on their own. */
  diceCost: number
  /** The dice that can pay for it now. */
  diceOptions: number[]
  /** One legal action per possible target and fitting die; empty while it cannot be used. */
  actions: DuelAction[]
}

type Duel = Pick<DuelView, 'match' | 'legal_actions'>

const ACTIVATED: Record<string, DuelAction['kind']> = {
  ON_DIE_ASSIGNED: 'assign_die_ability',
  ON_SACRIFICE: 'sacrifice_dice',
}

function payingDice(duel: Duel, actions: DuelAction[]): number[] {
  if (actions.length === 0) return []
  // A die ability has its own action per fitting die; a sacrifice takes any unused dice.
  if (actions[0].die_index != null) return [...new Set(actions.flatMap((action) => action.die_index ?? []))]
  return duel.match.you.rolled_dice.flatMap((die, index) => (die.assigned_to ? [] : [index]))
}

/** Everything the own fighter can do besides attacking, in the order of its card. */
export function fighterAbilities(duel: Duel, uid: string): FighterAbility[] {
  const fighter = duel.match.you.paths.find((item) => item?.uid === uid)
  const abilities = fighter ? (duel.match.card_catalog[fighter.card_id]?.abilities ?? []) : []
  return abilities.map((ability, index) => {
    const kind = ACTIVATED[ability.trigger]
    const actions = duel.legal_actions.filter(
      (action) => kind && action.kind === kind && action.fighter_uid === uid && action.ability_index === index,
    )
    return {
      key: `${uid}-${index}`,
      fighterName: fighter?.name ?? '',
      ability,
      text: describeAbility(ability).description,
      activatable: Boolean(kind),
      diceCost: kind ? (ability.dice_cost ?? 1) : 0,
      diceOptions: payingDice(duel, actions),
      actions,
    }
  })
}

/** The own fighters with an ability that can be used right now. */
export function fightersWithAbility(actions: DuelAction[]): string[] {
  const kinds = Object.values(ACTIVATED)
  return [...new Set(actions.flatMap((action) => (kinds.includes(action.kind) ? (action.fighter_uid ?? []) : [])))]
}
