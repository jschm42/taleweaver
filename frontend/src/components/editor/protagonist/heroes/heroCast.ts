/** Draft helpers for the adventure's characters (Protagonist page and character pages). */
import type { AdventureCharacter, CharacterKit, HeroSelection, HeroSources } from '@/types/heroes'

/** Reserved for the stand-in protagonist of an adventure without characters. */
export const GHOST_HERO_ID = 'GHOST'
export const MAX_PRESETS = 8

export interface HeroCastDraft {
  characters: AdventureCharacter[]
  selection: HeroSelection
}

type AdventureRecord = Record<string, unknown> | undefined

export const EQUIPMENT_SLOTS = [
  { key: 'Head', label: 'Head' },
  { key: 'Neck', label: 'Necklace / amulet' },
  { key: 'Chest', label: 'Armor / chest' },
  { key: 'Back', label: 'Cloak / back' },
  { key: 'Arms', label: 'Bracers / arms' },
  { key: 'Hands', label: 'Gloves / hands' },
  { key: 'Waist', label: 'Belt / waist' },
  { key: 'Legs', label: 'Greaves / legs' },
  { key: 'Feet', label: 'Boots / feet' },
  { key: 'Ring_1', label: 'Left ring' },
  { key: 'Ring_2', label: 'Right ring' },
  { key: 'MainHand', label: 'Main hand weapon' },
  { key: 'OffHand', label: 'Off hand shield / weapon' },
] as const

function copyKit(raw: Partial<CharacterKit> | undefined): CharacterKit {
  return { inventory: [...(raw?.inventory ?? [])], equipment: { ...(raw?.equipment ?? {}) } }
}

/** A complete character as the editor edits it (missing fields get their defaults). */
export function characterOf(raw: Partial<AdventureCharacter>): AdventureCharacter {
  return {
    ...newCharacter(raw.name ?? '', new Set()),
    ...JSON.parse(JSON.stringify(raw)),
    starting_inventory: [...(raw.starting_inventory ?? [])],
    starting_equipment: { ...(raw.starting_equipment ?? {}) },
  }
}

const HERO_SOURCES: HeroSources[] = ['adventure', 'library', 'both']

/** What players may play; older data with only `allow_library` reads as both. */
export function heroSourcesOf(selection: Partial<HeroSelection>): HeroSources {
  if (selection.hero_sources && HERO_SOURCES.includes(selection.hero_sources)) return selection.hero_sources
  return selection.allow_library === true ? 'both' : 'adventure'
}

export function castOf(adventure: AdventureRecord): HeroCastDraft {
  const selection = (adventure?.character_selection ?? {}) as Partial<HeroSelection>
  const characters = ((adventure?.character_presets ?? []) as Partial<AdventureCharacter>[]).map(characterOf)
  return {
    characters,
    selection: {
      hero_sources: heroSourcesOf(selection),
      mode: selection.mode === 'choose' ? 'choose' : 'fixed',
      default_hero_id: selection.default_hero_id || characters[0]?.id || '',
      known_tags: [...(selection.known_tags ?? [])],
      allow_library: heroSourcesOf(selection) !== 'adventure',
      allow_portrait_redraw: selection.allow_portrait_redraw === true,
      stat_rules: selection.stat_rules ? JSON.parse(JSON.stringify(selection.stat_rules)) : null,
      library_kit: copyKit(selection.library_kit),
    },
  }
}

/** An upper-case character id from a name, unique among `taken` (GHOST is reserved). */
export function presetIdFor(name: string, taken: Set<string>): string {
  const base = name.trim().toUpperCase().replace(/[^A-Z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 34) || 'HERO'
  let id = base === GHOST_HERO_ID ? `${base}_2` : base
  for (let n = 2; taken.has(id); n += 1) id = `${base}_${n}`
  return id
}

export function newCharacter(name: string, taken: Set<string>): AdventureCharacter {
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
    exp: 0,
    talents: [],
    special_actions: [],
    starting_inventory: [],
    starting_equipment: {},
    on_hp_change_script: '',
    on_hp_change_text: '',
    on_status_change_script: '',
    on_status_change_text: '',
  }
}

/** Lower-case tags as the server stores them (letters, digits, - and _). */
export function cleanTags(tags: string[]): string[] {
  const clean = tags
    .map((tag) => tag.trim().toLowerCase().replace(/\s+/g, '-'))
    .filter((tag) => /^[a-z0-9_-]{1,32}$/.test(tag))
  return [...new Set(clean)].slice(0, 12)
}

/** The character `id` of the adventure, if there is one (the portrait dialog shows its texts). */
export function findPreset(adventure: AdventureRecord, id: string): AdventureCharacter | undefined {
  return castOf(adventure).characters.find((p) => p.id === id)
}
