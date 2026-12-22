/** A card's rules text in pieces, with the dice it asks for as pictures between the words. */
import type { AbilityBlock, CardDefinition } from '@/types/cards'
import { growthText, isGrowth } from '@/utils/cardGlossary'
import { abilityEffectText, formatKeywordTag, triggerLabel } from '@/utils/cardRulesClient'
import { abilityNeed, priceNeed, type DiceNeed } from '@/utils/diceNeed'

export type RulesSegment = string | DiceNeed

export function abilitySegments(ability: AbilityBlock): RulesSegment[] {
  const need = abilityNeed(ability)
  const pair = ability.pair ? ' if you have a pair' : ''
  const effect = `${pair}: ${abilityEffectText(ability)}.`
  const trigger = triggerLabel(ability.trigger)
  if (!need) return [`${trigger}${effect}`]
  if (isGrowth(ability)) return ['Each ', need, `: ${growthText(ability)}.`]
  if (need.burning || ability.trigger === 'ON_DIE_ASSIGNED') return [need, effect]
  return [`${trigger} with `, need, effect]
}

/** Says the same as `renderCardRulesText`. */
export function cardSegments(
  card: Pick<CardDefinition, 'kind' | 'dice_price' | 'duration' | 'keywords' | 'abilities'>,
): RulesSegment[] {
  const sentences: RulesSegment[][] = []
  if (card.dice_price) sentences.push(['Costs ', priceNeed(card.dice_price), '.'])
  if (card.kind === 'SEAL') {
    const turns = card.duration === 1 ? 'turn' : 'turns'
    sentences.push([card.duration ? `Lasts ${card.duration} ${turns}.` : 'Permanent seal.'])
  }
  if (card.keywords.length > 0) sentences.push([`${card.keywords.map(formatKeywordTag).join(', ')}.`])
  sentences.push(...card.abilities.map(abilitySegments))
  return sentences.flatMap((sentence, index) => (index === 0 ? sentence : [' ', ...sentence]))
}
