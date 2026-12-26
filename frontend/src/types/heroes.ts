/** Selectable heroes (docs/specs/selectable_protagonists.md). */

export type HeroAttributes = Record<
  'strength' | 'dexterity' | 'intelligence' | 'wisdom' | 'charisma' | 'armor_class',
  number
>

/** A talent or special action in the hero detail view. */
export interface HeroAbility {
  name: string
  description: string
  cost: number
  cost_type: string
  max_uses?: number | null
}

/** A starting item in the hero detail view; `slot` is set for worn items. */
export interface HeroItem {
  id: string
  name: string
  description: string
  image_url: string | null
  item_type: string | null
  slot: string | null
}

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
  /** `library`: one of the player's own characters (id `library:<id>`); `ghost`: the stand-in. */
  source?: 'adventure' | 'library' | 'ghost'
  /** Library heroes: original values of the stats the adventure's limits changed. */
  adjusted?: Record<string, number>
  /** Library heroes: talents that cannot work in this adventure and are left out. */
  unavailable_talents?: string[]
  /** Detail view: profile texts, abilities and starting items. */
  goal?: string
  personality?: string
  appearance?: string
  talents?: HeroAbility[]
  special_actions?: HeroAbility[]
  items?: HeroItem[]
}

/**
 * What players may play: the adventure's prepared characters, their own library characters
 * (or one they create at the start), or both (the player picks the kind first).
 */
export type HeroSources = 'adventure' | 'library' | 'both'

export interface HeroChoices {
  hero_sources?: HeroSources
  /** Applies to the prepared characters: `fixed` offers only the preselected one. */
  mode: 'fixed' | 'choose'
  /** The start opens the selection instead of playing the preselected hero right away. */
  ask?: boolean
  /** The player may create a new own character on the selection screen. */
  can_create?: boolean
  default_hero_id: string
  known_tags: string[]
  allow_library?: boolean
  /** Library heroes may get their portrait redrawn in the adventure's style. */
  portrait_redraw?: boolean
  /** A new own character may get a portrait drawn in the adventure's style. */
  can_draw_portrait?: boolean
  heroes: HeroCard[]
  /** False when the adventure has no character: only the Ghost (and own characters) can play. */
  playable?: boolean
  no_characters_message?: string
  /** The adventure's dialog skin and tone; the selection screen wears that skin. */
  ui_theme?: { skin?: string | null; accent?: string | null } | null
  adventure_tone?: unknown
}

/** A character sheet: a library character, and the base of an adventure's characters. */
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

/** The protagonist triggers of a character. */
export type CharacterTriggerKey =
  | 'on_hp_change_script'
  | 'on_hp_change_text'
  | 'on_status_change_script'
  | 'on_status_change_text'

/** One playable character of an adventure: a full sheet with its own starting items. */
export interface AdventureCharacter extends HeroPreset, Record<CharacterTriggerKey, string> {
  exp: number
  /** Item ids carried at the start. */
  starting_inventory: string[]
  /** Slot (Head, MainHand, Ring_1, ...) -> item id. */
  starting_equipment: Record<string, string>
}

/** Starting items (the adventure's kit for players' own library characters). */
export interface CharacterKit {
  inventory: string[]
  equipment: Record<string, string>
}

/** What an AI generation can fill in: profile, stats, starting items, combat skills. */
export type GenerationPart = 'profile' | 'stats' | 'items' | 'combat'

/** The sheet fields an AI generation returns: only those of the requested parts. */
export type GeneratedCharacter = Partial<
  Pick<
    AdventureCharacter,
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
    | 'starting_inventory'
    | 'starting_equipment'
    | 'talents'
    | 'special_actions'
  >
>

export interface CharacterGenerateRequest {
  prompt: string
  name: string
  /** Editor only: let the adventure's setting shape the character. */
  use_setting?: boolean
  /** What to generate; default profile and stats. */
  parts?: GenerationPart[]
  /** The form's current sheet: the other parts build on it. */
  sheet?: Record<string, unknown>
}

/** The form fields with their own AI button. */
export type GeneratedField = 'name' | 'role' | 'teaser' | 'description' | 'goal' | 'character' | 'appearance' | 'tags'

export interface CharacterFieldRequest {
  field: GeneratedField
  /** The author's description of the character; may be empty. */
  prompt: string
  use_setting?: boolean
  /** The form's current sheet: the field has to fit it. */
  sheet: Record<string, unknown>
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
  /** The parts the author may pick; omitted = profile and stats together. */
  parts?: GenerationPart[]
  generate(request: CharacterGenerateRequest): Promise<GeneratedCharacter>
  /** Writes one field; the answer holds only that field. */
  generateField(request: CharacterFieldRequest): Promise<GeneratedCharacter>
  suggest(request: CharacterIdeaRequest): Promise<string>
}

export interface HeroSelection {
  hero_sources: HeroSources
  mode: 'fixed' | 'choose'
  default_hero_id: string
  known_tags: string[]
  /** Derived by the server from `hero_sources` (true unless `adventure`). */
  allow_library: boolean
  allow_portrait_redraw: boolean
  stat_rules: StatRules | null
  /** What players' own library characters start with. */
  library_kit: CharacterKit
}

/** An adventure's limits for library heroes (spec section 5.3); every part is optional. */
export interface StatRules {
  attributes?: { min: number; max: number }
  attribute_budget?: number
  hp?: [number, number]
  stamina?: [number, number]
  mana?: [number, number]
}

export interface HeroCast {
  character_presets: AdventureCharacter[]
  character_selection: HeroSelection
}

/** `PUT .../editor/heroes`: the whole character list and/or the selection settings. */
export interface HeroCastUpdate {
  presets?: AdventureCharacter[]
  selection?: Partial<HeroSelection>
}

/** A character of the player's library; `sheet` has the shape of a hero preset. */
export interface LibraryCharacter {
  id: string
  sheet: HeroPreset
  /** The image style of the last drawn portrait (catalog name or free text). */
  image_style: string | null
  /** Optional favourite Talewyrd deck id for portal duels. */
  favorite_deck_id?: string | null
  updated_at: string
}

export interface DefaultCharacter {
  key: string
  name: string
  role: string
  teaser: string
  image_url: string | null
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

/** Image model for a new hero's portrait: the simple (standard) or the advanced (high) one. */
export type PortraitQuality = 'standard' | 'high'

/** A draft portrait of a new hero, drawn from the unsaved sheet. */
export interface PortraitDraftRequest {
  sheet: { name: string; role: string; appearance: string; description: string }
  quality: PortraitQuality
  /** The previous draft, deleted once the new one is drawn. */
  replace?: string | null
}
