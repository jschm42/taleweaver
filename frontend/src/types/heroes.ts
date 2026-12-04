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
  /** `library`: one of the player's own characters (id `library:<id>`). */
  source?: 'adventure' | 'library'
  /** Library heroes: original values of the stats the adventure's limits changed. */
  adjusted?: Record<string, number>
  /** Library heroes: talents that cannot work in this adventure and are left out. */
  unavailable_talents?: string[]
}

export interface HeroChoices {
  mode: 'fixed' | 'choose'
  default_hero_id: string
  known_tags: string[]
  allow_library?: boolean
  /** Library heroes may get their portrait redrawn in the adventure's style. */
  portrait_redraw?: boolean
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

/** Sheet fields an AI generation fills in; the form keeps id, portrait, voice and talents. */
export type GeneratedCharacter = Pick<
  HeroPreset,
  | 'name'
  | 'role'
  | 'teaser'
  | 'description'
  | 'goal'
  | 'character'
  | 'appearance'
  | 'tags'
  | 'hp'
  | 'stamina'
  | 'mana'
  | keyof HeroAttributes
>

export interface CharacterGenerateRequest {
  prompt: string
  name: string
  /** Editor only: let the adventure's setting shape the character. */
  use_setting?: boolean
}

export interface CharacterIdeaRequest {
  prompt: string
  /** The form's current name; the idea uses it. */
  name: string
  use_setting?: boolean
}

/** Where a character form sends its AI requests (library or the adventure editor). */
export interface CharacterGenerator {
  /** Show the "use the adventure's setting" switch (inside an adventure only). */
  withSetting: boolean
  generate(request: CharacterGenerateRequest): Promise<GeneratedCharacter>
  suggest(request: CharacterIdeaRequest): Promise<string>
}

export interface HeroSelection {
  mode: 'fixed' | 'choose'
  default_hero_id: string
  known_tags: string[]
  default_tags: string[]
  default_teaser: string
  allow_library: boolean
  allow_portrait_redraw: boolean
  stat_rules: StatRules | null
}

/** An adventure's limits for library heroes (spec section 5.3); every part is optional. */
export interface StatRules {
  attributes?: { min: number; max: number }
  attribute_budget?: number
  hp?: [number, number]
  stamina?: [number, number]
  mana?: [number, number]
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
