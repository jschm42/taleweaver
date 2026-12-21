/** Player-facing glossary and hover descriptions for Talewyrd keywords and abilities. */

import type { AbilityBlock } from '@/types/cards'
import { abilityNow, scalingText, type PileSizes } from '@/utils/discardScaling'

export interface KeywordInfo {
  key: string
  label: string
  description: string
}

export interface AbilityInfo {
  tag: string
  /** The tag without what comes before its effect; used behind pictures of dice. */
  shortEffect: string
  title: string
  description: string
  details: string[]
}

const KEYWORD_DESCRIPTIONS: Record<string, { label: string; description: string }> = {
  SWIFT: {
    label: 'Swift',
    description: 'May attack on the same turn it is played.',
  },
  WARDEN: {
    label: 'Warden',
    description: 'Intercepts attacks aimed at adjacent empty paths.',
  },
  BREAKTHROUGH: {
    label: 'Breakthrough',
    description: 'Excess combat damage carries over to enemy Vitality.',
  },
  TOUGH: {
    label: 'Tough',
    description: 'Reduces the first hit this fighter takes each round by N.',
  },
  LUCKY: {
    label: 'Lucky',
    description: 'An attack die on this fighter adds 1 more damage.',
  },
  SLUGGISH: {
    label: 'Sluggish',
    description: 'Only attacks with an attack die, while other fighters attack every turn.',
  },
  ECHO: {
    label: 'Echo',
    description: 'Returns to your hand the first time this fighter falls.',
  },
  SPARK: {
    label: 'Spark',
    description: 'Deals N damage to the opposite fighter (or enemy Vitality if empty) when played.',
  },
  TWIN: {
    label: 'Twin',
    description: 'Triggers twice when you rolled a pair (two dice showing the same value).',
  },
  THORNS: {
    label: 'Thorns',
    description: 'Every fighter that attacks this one takes N damage.',
  },
  WALL: {
    label: 'Wall',
    description: 'Every hit deals N less damage, but at least 1 gets through.',
  },
  RANGED: {
    label: 'Ranged',
    description: 'Attacks without being struck back. Thorns still hurt it.',
  },
  SOARING: {
    label: 'Soaring',
    description: 'Attacks over enemy fighters straight at Vitality. Only Soaring or Skywatch fighters stop it.',
  },
  SKYWATCH: {
    label: 'Skywatch',
    description: 'Stops attacks of Soaring fighters.',
  },
}

/** What a keyword with a number does, once the number is known. */
const VALUED_KEYWORDS: Record<string, (value: number) => string> = {
  TOUGH: (value) => `Reduces the first hit this fighter takes each round by ${value}.`,
  SPARK: (value) => `Deals ${value} damage to the opposite fighter (or enemy Vitality if empty) when played.`,
  THORNS: (value) => `Every fighter that attacks this one takes ${value} damage.`,
  WALL: (value) => `Every hit deals ${value} less damage, but at least 1 gets through.`,
}

/** One die for a lasting bonus of the fighter itself; may be repeated with every unused die. */
export function isGrowth(ab: AbilityBlock): boolean {
  if (ab.per_discard || ab.trigger !== 'ON_SACRIFICE' || (ab.dice_cost ?? 1) !== 1 || ab.target !== 'SELF') return false
  if (ab.effect === 'MIGHT_MOD') return ab.amount > 0
  return ab.effect === 'GRANT_KEYWORD' && /^(THORNS|WALL)\b/i.test(ab.keyword ?? '')
}

/** "+1 Might" or "+1 Thorns" */
export function growthText(ab: AbilityBlock): string {
  if (ab.effect === 'MIGHT_MOD') return `+${ab.amount} Might`
  const [key = '', value] = (ab.keyword ?? '').split(':', 2)
  return `+${parsePositiveInt(value)} ${titleCase(key)}`
}

const TRIGGER_META: Record<string, { label: string; short: string; timing: string }> = {
  ON_PLAY: {
    label: 'When played',
    short: 'On play',
    timing: 'Triggers immediately when this card enters play.',
  },
  ON_DIE_ASSIGNED: {
    label: 'When a die is assigned',
    short: 'Die assigned',
    timing: 'Triggers when you assign one of your rolled dice to this ability.',
  },
  ON_ATTACK: {
    label: 'When attacking',
    short: 'On attack',
    timing: 'Triggers when this fighter declares an attack.',
  },
  ON_FALL: {
    label: 'When it falls',
    short: 'On fall',
    timing: 'Triggers when this fighter is defeated and leaves the path.',
  },
  ON_DAMAGED: {
    label: 'When damaged (once per round)',
    short: 'On damage',
    timing: 'Triggers the first time in a round that this fighter takes damage and survives it.',
  },
  ON_HEALED: {
    label: 'When healed (once per round)',
    short: 'On heal',
    timing: 'Triggers the first time in a round that this fighter regains lost Endurance.',
  },
  ON_TURN_START: {
    label: 'At turn start',
    short: 'Turn start',
    timing: "Triggers automatically at the start of its owner's turn.",
  },
  ON_TURN_END: {
    label: 'At turn end',
    short: 'Turn end',
    timing: "Triggers automatically at the end of its owner's turn.",
  },
  ON_STAR_ROLLED: {
    label: 'When a star is rolled',
    short: 'Star rolled',
    timing: 'Triggers whenever you roll a Star joker face on a die.',
  },
  ON_SACRIFICE: {
    label: 'Sacrifice dice',
    short: 'Sacrifice',
    timing:
      'Give up any of your unused dice, whatever they show. Costs no Ember; once per round, from the round after the fighter was played (Swift: at once).',
  },
}

const TARGET_LABELS: Record<string, string> = {
  SELF: 'this fighter',
  SELF_VITALITY: 'your Vitality',
  ENEMY_VITALITY: 'enemy Vitality',
  OPPOSITE_FIGHTER: 'the opposite fighter',
  ENEMY_FIGHTER: 'an enemy fighter',
  ALLY_FIGHTER: 'an allied fighter',
  ALL_ENEMY_FIGHTERS: 'all enemy fighters',
  ALL_ALLY_FIGHTERS: 'all allied fighters',
  RANDOM_ENEMY_FIGHTER: 'a random enemy fighter',
  ASSIGNED_DIE: 'the assigned die',
  ENEMY_SEAL: 'an enemy seal',
}

const EFFECT_DETAILS: Record<string, string[]> = {
  DESTROY: ['The fighter falls whatever its Endurance, Tough, Wall or block. Echo and "When it falls" still work.'],
  BREAK_SEAL: ['The seal goes to the discard pile without firing. Without an enemy seal nothing happens.'],
}

function titleCase(raw: string): string {
  return raw
    .toLowerCase()
    .split('_')
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

function parsePositiveInt(raw: string | undefined): number {
  const parsed = raw ? Number.parseInt(raw, 10) : Number.NaN
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 1
}

export function describeKeyword(raw: string): KeywordInfo {
  const cleaned = raw.trim()
  const [rawKey = '', rawVal] = cleaned.split(':', 2)
  const key = rawKey.trim().toUpperCase()
  const meta = KEYWORD_DESCRIPTIONS[key]
  if (!meta) {
    const label = rawVal ? `${titleCase(key)} ${rawVal.trim()}` : titleCase(key || cleaned)
    return { key, label, description: 'Special card keyword.' }
  }

  const describeValue = VALUED_KEYWORDS[key]
  if (!describeValue) {
    return { key, label: meta.label, description: meta.description }
  }

  const value = parsePositiveInt(rawVal)
  return { key, label: `${meta.label} ${value}`, description: describeValue(value) }
}

/** Each keyword once; of repeated ones the last counts, so a fighter's own values beat its card's. */
export function describeKeywords(raws: string[]): KeywordInfo[] {
  const unique = new Map<string, KeywordInfo>()
  for (const raw of raws) {
    const info = describeKeyword(raw)
    if (info.key) unique.set(info.key, info)
  }
  return [...unique.values()]
}

function formatEffect(ab: AbilityBlock): string {
  const target = TARGET_LABELS[ab.target] ?? titleCase(ab.target).toLowerCase()
  const amt = ab.amount
  const sign = amt >= 0 ? '+' : ''
  const drawNoun = amt === 1 ? 'card' : 'cards'
  const kwLabel = ab.keyword ? describeKeyword(ab.keyword).label : ''

  switch (ab.effect.toUpperCase()) {
    case 'DAMAGE':
      return `deal ${amt} damage to ${target}`
    case 'HEAL':
      return `restore ${amt} to ${target}`
    case 'DRAW':
      return `draw ${amt} ${drawNoun}`
    case 'EMBER':
      return `gain ${amt} Ember`
    case 'REROLL':
      return 'gain an extra reroll'
    case 'DIE_MOD':
      return `give ${target} ${sign}${amt}`
    case 'MIGHT_MOD':
      return `give ${target} ${sign}${amt} Might`
    case 'GRANT_KEYWORD':
      return kwLabel ? `grant ${kwLabel} to ${target}` : 'grant a keyword'
    case 'RETURN_TO_HAND':
      return `return ${target} to its owner's hand`
    case 'DESTROY':
      return `destroy ${target}`
    case 'BREAK_SEAL':
      return `break ${target}`
    default:
      return `${titleCase(ab.effect).toLowerCase()} (${amt}) on ${target}`
  }
}

function formatShortEffect(ab: AbilityBlock): string {
  const amt = ab.amount
  const sign = amt >= 0 ? '+' : ''
  const kwLabel = ab.keyword ? describeKeyword(ab.keyword).label : ''
  switch (ab.effect.toUpperCase()) {
    case 'DAMAGE':
      return `Deal ${amt}`
    case 'HEAL':
      return `Heal ${amt}`
    case 'DRAW':
      return `Draw ${amt}`
    case 'EMBER':
      return `+${amt} Ember`
    case 'REROLL':
      return 'Extra reroll'
    case 'DIE_MOD':
      return `Die ${sign}${amt}`
    case 'MIGHT_MOD':
      return `${sign}${amt} Might`
    case 'GRANT_KEYWORD':
      return kwLabel ? `Grant ${kwLabel}` : 'Grant keyword'
    case 'RETURN_TO_HAND':
      return 'Return to hand'
    case 'DESTROY':
      return 'Destroy'
    case 'BREAK_SEAL':
      return 'Break seal'
    default:
      return titleCase(ab.effect)
  }
}

function formatConditionPhrase(ab: AbilityBlock): string {
  const parts: string[] = []
  if (ab.die_exact != null) {
    parts.push(`on a die of exactly ${ab.die_exact}`)
  } else if (ab.die_min != null) {
    parts.push(`with a die of ${ab.die_min} or more`)
  }
  if (ab.pair) {
    parts.push('if you have a pair')
  }
  return parts.join(' and ')
}

function buildConditionDetails(ab: AbilityBlock): string[] {
  const details: string[] = []
  if (ab.die_exact != null) {
    details.push(`Requires an assigned die showing exactly ${ab.die_exact}.`)
  } else if (ab.die_min != null) {
    details.push(`Requires an assigned die showing ${ab.die_min} or higher.`)
  }
  if (ab.pair) {
    details.push('Requires a pair (two dice showing the same value) in your roll.')
  }
  return details
}

function buildTagPrefix(ab: AbilityBlock, shortTrigger: string): string {
  if (ab.die_exact != null) return `Die =${ab.die_exact}`
  if (ab.die_min != null) return `Die ${ab.die_min}+`
  if (ab.pair) return 'Pair'
  return shortTrigger
}

/** What the abilities that depend on a discard pile would do right now. */
export function describeScaledNow(abilities: AbilityBlock[], piles: PileSizes): string[] {
  return abilities
    .filter((ability) => ability.per_discard)
    .map((ability) => abilityNow(ability, piles))
    .map((ability) => (ability.amount === 0 ? 'nothing, the pile is too small' : formatEffect(ability)))
}

export function describeAbility(ab: AbilityBlock): AbilityInfo {
  if (isGrowth(ab)) {
    return {
      tag: `Grows: ${growthText(ab)}`,
      shortEffect: growthText(ab),
      title: 'Grows',
      description: `Each sacrificed die: ${growthText(ab)}.`,
      details: [
        'Give up any of your unused dice, one at a time and as many as you like. The bonus stays until the fighter leaves its path.',
        ...(ab.keyword ? [describeKeyword(ab.keyword).description] : []),
      ],
    }
  }
  const triggerKey = ab.trigger.toUpperCase()
  const trigger = TRIGGER_META[triggerKey] ?? {
    label: titleCase(triggerKey),
    short: titleCase(triggerKey),
    timing: 'Triggers according to card rules.',
  }
  const condition = formatConditionPhrase(ab)
  const effectText = formatEffect(ab) + scalingText(ab.per_discard)
  const shortEffect = formatShortEffect(ab) + (ab.per_discard ? ' × discards' : '')
  const dice = triggerKey === 'ON_SACRIFICE' ? (ab.dice_cost ?? 1) : 0
  const prefix = dice > 0 ? `Sacrifice ${dice}` : buildTagPrefix(ab, trigger.short)
  const tag = `${prefix}: ${shortEffect}`

  const isDieWithCond = triggerKey === 'ON_DIE_ASSIGNED' && Boolean(condition)
  const description = isDieWithCond
    ? `${condition.charAt(0).toUpperCase() + condition.slice(1)}: ${effectText}.`
    : condition
      ? `${trigger.label} ${condition}: ${effectText}.`
      : `${dice > 0 ? `Sacrifice ${dice} ${dice === 1 ? 'die' : 'dice'}` : trigger.label}: ${effectText}.`

  const details = [trigger.timing, ...buildConditionDetails(ab)]
  if (ab.per_discard) details.push('Counts the pile at that moment. A trick lands there only after its effect.')
  details.push(...(EFFECT_DETAILS[ab.effect.toUpperCase()] ?? []))
  if (ab.effect.toUpperCase() === 'GRANT_KEYWORD' && ab.keyword) {
    const kw = describeKeyword(ab.keyword)
    details.push(`${kw.label}: ${kw.description}`)
  }

  return {
    tag,
    shortEffect,
    title: trigger.label,
    description,
    details,
  }
}
