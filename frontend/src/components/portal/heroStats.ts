/** Vitals and attributes of a hero card, shared by the selection footer and the detail view. */
import type { HeroAttributes, HeroCard } from '@/types/heroes'

export type HeroStatKey = keyof HeroAttributes | 'hp' | 'stamina' | 'mana'

export const HERO_STATS: { key: HeroStatKey; label: string }[] = [
  { key: 'hp', label: 'HP' },
  { key: 'stamina', label: 'STA' },
  { key: 'mana', label: 'MP' },
  { key: 'strength', label: 'STR' },
  { key: 'dexterity', label: 'DEX' },
  { key: 'intelligence', label: 'INT' },
  { key: 'wisdom', label: 'WIS' },
  { key: 'charisma', label: 'CHA' },
  { key: 'armor_class', label: 'AC' },
]

export function statValue(hero: HeroCard, key: HeroStatKey): number | string {
  if (key === 'hp' || key === 'stamina' || key === 'mana') return hero.vitals?.[key] ?? '–'
  return hero.attributes?.[key] ?? '–'
}

/** The library value before the adventure's limits, when they changed it. */
export function originalValue(hero: HeroCard, key: string): number | null {
  const value = hero.adjusted?.[key]
  return typeof value === 'number' ? value : null
}
