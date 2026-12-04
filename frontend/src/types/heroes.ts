/** Selectable heroes (docs/specs/selectable_protagonists.md). */

export type HeroAttributes = Record<
  'strength' | 'dexterity' | 'intelligence' | 'wisdom' | 'charisma' | 'armor_class',
  number
>

/** One selectable hero on the session start screen. */
export interface HeroCard {
  id: string
  name: string
  role: string
  teaser: string
  description: string
  profile_image: string | null
  tags: string[]
  attributes: HeroAttributes
  vitals: Record<'hp' | 'stamina' | 'mana', number>
}

export interface HeroChoices {
  mode: 'fixed' | 'choose'
  default_hero_id: string
  known_tags: string[]
  heroes: HeroCard[]
  /** The adventure's dialog skin and tone; the selection screen wears that skin. */
  ui_theme?: { skin?: string | null; accent?: string | null } | null
  adventure_tone?: unknown
}

/** A hero preset of an adventure (the default hero is the protagonist itself, id HERO). */
export interface HeroPreset extends HeroAttributes {
  id: string
  name: string
  role: string
  teaser: string
  description: string
  goal: string
  character: string
  appearance: string
  voice: string
  profile_image: string | null
  tags: string[]
  hp: number
  stamina: number
  mana: number
  talents: Record<string, unknown>[]
  special_actions: Record<string, unknown>[]
}

export interface HeroSelection {
  mode: 'fixed' | 'choose'
  default_hero_id: string
  known_tags: string[]
  default_tags: string[]
  default_teaser: string
}

export interface KitExtra {
  tag: string
  inventory: string[]
  equipment: Record<string, string>
}

export interface HeroCast {
  character_presets: HeroPreset[]
  character_selection: HeroSelection
  starting_kit_extras: KitExtra[]
}

export interface HeroCastUpdate {
  presets?: HeroPreset[]
  selection?: Partial<HeroSelection>
  kit_extras?: KitExtra[]
}

/** A character of the player's library; `sheet` has the shape of a hero preset. */
export interface LibraryCharacter {
  id: string
  sheet: HeroPreset
  /** The image style of the last drawn portrait (catalog name or free text). */
  image_style: string | null
  updated_at: string
}

export interface LibraryCharacterImport extends LibraryCharacter {
  /** Data of an older bundle that was dropped (e.g. starting items). */
  warnings: string[]
}

export interface PortraitRequest {
  image_style?: string
  prompt?: string
  use_advanced_model?: boolean
}
