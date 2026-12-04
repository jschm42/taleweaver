/** Draft helpers for the Protagonist page's "Selectable heroes" tab. */
import type { HeroPreset, HeroSelection, KitExtra } from '@/types/heroes'

export const DEFAULT_HERO_ID = 'HERO'
export const MAX_PRESETS = 8

export interface HeroCastDraft {
  presets: HeroPreset[]
  selection: HeroSelection
  kitExtras: KitExtra[]
}

type AdventureRecord = Record<string, unknown> | undefined

export function castOf(adventure: AdventureRecord): HeroCastDraft {
  const selection = (adventure?.character_selection ?? {}) as Partial<HeroSelection>
  return {
    presets: ((adventure?.character_presets ?? []) as HeroPreset[]).map((p) => ({ ...p })),
    selection: {
      mode: selection.mode === 'choose' ? 'choose' : 'fixed',
      default_hero_id: selection.default_hero_id || DEFAULT_HERO_ID,
      known_tags: [...(selection.known_tags ?? [])],
      default_tags: [...(selection.default_tags ?? [])],
      default_teaser: selection.default_teaser ?? '',
      allow_library: selection.allow_library === true,
      allow_portrait_redraw: selection.allow_portrait_redraw === true,
      stat_rules: selection.stat_rules ? JSON.parse(JSON.stringify(selection.stat_rules)) : null,
    },
    kitExtras: ((adventure?.starting_kit_extras ?? []) as KitExtra[]).map((e) => ({
      tag: e.tag,
      inventory: [...e.inventory],
      equipment: { ...e.equipment },
    })),
  }
}

/** An upper-case preset id from a name, unique among `taken` (HERO is reserved). */
export function presetIdFor(name: string, taken: Set<string>): string {
  const base = name.trim().toUpperCase().replace(/[^A-Z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 34) || 'HERO_PRESET'
  let id = base === DEFAULT_HERO_ID ? `${base}_2` : base
  for (let n = 2; taken.has(id); n += 1) id = `${base}_${n}`
  return id
}

export function newPreset(name: string, taken: Set<string>): HeroPreset {
  return {
    id: presetIdFor(name, taken),
    name,
    role: '',
    teaser: '',
    description: '',
    goal: '',
    character: '',
    appearance: '',
    voice: '',
    profile_image: null,
    tags: [],
    hp: 100,
    stamina: 100,
    mana: 100,
    strength: 10,
    dexterity: 10,
    intelligence: 10,
    wisdom: 10,
    charisma: 10,
    armor_class: 10,
    talents: [],
    special_actions: [],
  }
}

/** Lower-case tags as the server stores them (letters, digits, - and _). */
export function cleanTags(tags: string[]): string[] {
  const clean = tags
    .map((tag) => tag.trim().toLowerCase().replace(/\s+/g, '-'))
    .filter((tag) => /^[a-z0-9_-]{1,32}$/.test(tag))
  return [...new Set(clean)].slice(0, 12)
}

/** The hero preset `id` of the adventure, if it is one (the portrait dialog shows its texts). */
export function findPreset(adventure: AdventureRecord, id: string): HeroPreset | undefined {
  return ((adventure?.character_presets ?? []) as HeroPreset[]).find((p) => p.id === id)
}
