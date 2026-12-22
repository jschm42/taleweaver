/** Type definitions for the Talewyrd card and dice game (K1–K2). */
import type { DuelArena } from '@/types/cardArenas'

export type CardKind = 'FIGHTER' | 'TRICK' | 'SEAL'
export type CardRarity = 'COMMON' | 'UNCOMMON' | 'RARE' | 'LEGENDARY'
export type RulesVariant = 'standard' | 'quick'
export type AiSkill = 'novice' | 'adept' | 'master'
export type AiStyle = 'cautious' | 'aggressive' | 'playful'
export type DuelSide = 'player' | 'opponent'
export type DieFace = number | 'STAR'

export interface DieDefinition {
  id: string
  name: string
  sides: 4 | 6 | 8 | 10 | 12
  faces: DieFace[]
}

export interface AbilityBlock {
  trigger: string
  effect: string
  target: string
  amount: number
  keyword?: string | null
  die_min?: number | null
  die_exact?: number | null
  pair?: boolean
  /** ON_SACRIFICE only: how many rolled dice the ability costs. */
  dice_cost?: number | null
  /** The amount counts once for every `cards` cards in a discard pile. */
  per_discard?: DiscardScaling | null
}

export interface DiscardScaling {
  pile: 'OWN' | 'ENEMY'
  cards: number
}

/** Rolled dice a card costs on top of its Ember; without a condition any faces will do. */
export interface DicePrice {
  count: number
  die_min?: number | null
  die_exact?: number | null
  matching?: boolean
}

/** The work a copy was made from; core cards have the origin `CORE:<id>`. */
export interface BasedOn {
  name: string
  author?: string | null
  version?: string | null
  origin_id: string
}

export interface CardDefinition {
  id: string
  set_id: string
  name: string
  kind: CardKind
  cost: number
  dice_price?: DicePrice | null
  might: number
  endurance: number
  duration?: number | null
  keywords: string[]
  abilities: AbilityBlock[]
  rules_text: string
  flavor: string
  rarity: CardRarity
  origin: string
  author?: string | null
  copyright?: string | null
  license?: string | null
  license_url?: string | null
  age_rating?: number | null
  version?: string
  based_on?: BasedOn | null
  image_style?: string | null
  image_url?: string | null
  image_prompt?: string | null
}

export type PowerRating = 'WEAK' | 'FAIR' | 'STRONG' | 'OVERPOWERED'

export interface CardBudgetReport {
  used: number
  budget: number
  margin: number
  /** 100 = the typical card of its kind for the same price. */
  power: number
  rating: PowerRating
}

export interface CardUsageRef {
  id: string
  name: string
}

/** `modified`: installed and changed before originals became read-only. */
export type CardState = 'core' | 'own' | 'original' | 'modified'

export interface CardCatalogItem {
  id: string
  definition: CardDefinition
  budget: CardBudgetReport
  used_in_decks: CardUsageRef[]
  /** A core card: neither deleted nor exported. */
  readonly: boolean
  state: CardState
  /** Only a copy can be changed. */
  locked: boolean
  /** The artwork may be set, on a locked card as a personal picture. */
  art_editable: boolean
  /** The version of the last export; a changed card needs a higher one. */
  released_version: string | null
}

export interface CardCatalogResponse {
  cards: CardCatalogItem[]
  sets: string[]
  origins: string[]
  keywords: string[]
  rarities: CardRarity[]
}

export interface DeckEntry {
  card_id: string
  count: number
}

export interface DeckValidationResult {
  valid: boolean
  errors: string[]
  warnings: string[]
  total_cards: number
  expected_cards: number
  legendary_count: number
  /** The average power of its cards. */
  power: number
  cost_curve: Record<string, number>
  kind_counts: Record<string, number>
  rarity_counts: Record<string, number>
}

export interface DeckStats {
  wins: number
  losses: number
}

export type DeckCoverSource = 'auto' | 'card' | 'image'

/** The stored cover choice and the image the deck shows. */
export interface DeckCover {
  source: DeckCoverSource
  card_id: string | null
  image_url: string | null
}

/** The choice sent when saving; `image` without a draft keeps the stored image. */
export interface DeckCoverChoice {
  source: DeckCoverSource
  card_id: string | null
  draft_url: string | null
}

/** The parts of an unsaved deck its cover is based on. */
export interface DeckCoverSubject {
  name: string
  description: string
  card_names: string[]
  image_prompt: string
}

export interface UserDeckRecord {
  id: string
  name: string
  description: string
  variant: RulesVariant
  image_style?: string | null
  cards: DeckEntry[]
  is_starter: boolean
  cover: DeckCover
  age_rating?: number | null
  /** Credits and version of an imported deck. */
  credits?: {
    author: string
    copyright: string
    license: string
    license_url: string
    based_on?: BasedOn | null
  } | null
  release?: string | null
  /** An installed original: only a copy can be changed. */
  locked?: boolean
  validation: DeckValidationResult
  stats: DeckStats
  updated_at: string | null
}

export interface DeckWritePayload {
  name: string
  description: string
  variant: RulesVariant
  image_style?: string | null
  cards: DeckEntry[]
  /** Left out: the cover stays as it is. */
  cover?: DeckCoverChoice
  /** Left out: the credits stay as they are. */
  credits?: {
    author: string
    copyright: string
    license: string
    license_url: string
  } | null
}

export interface DeckListResponse {
  decks: UserDeckRecord[]
  starter_decks: UserDeckRecord[]
}

export interface RolledDie {
  die_id: string
  name: string
  sides: number
  raw_value: DieFace
  is_star: boolean
  resolved_value: number | null
  assigned_to: string | null
  bonus: number
}

export interface FighterInstance {
  uid: string
  card_id: string
  name: string
  path: number
  might: number
  might_bonus: number
  endurance: number
  max_endurance: number
  keywords: string[]
  played_on_round: number
  attack_die_index: number | null
  tough_used_round: number
  echo_used: boolean
  /** Does not attack; the next attack on it is weaker. */
  blocking?: boolean
}

export interface SealInstance {
  uid: string
  card_id: string
  name: string
  remaining_turns: number | null
  target_path: number | null
}

export interface PublicPlayerMatchState {
  deck_name: string
  vitality: number
  max_vitality: number
  ember: number
  reroll_used: boolean
  extra_rerolls: number
  deck_count: number
  hand_count: number
  discard_count: number
  /** Card ids, the latest last. Duels read before this field existed have none. */
  discard?: string[]
  hand: CardDefinition[]
  paths: (FighterInstance | null)[]
  seals: SealInstance[]
  dice_bag: DieDefinition[]
  rolled_dice: RolledDie[]
}

export interface DuelLogEntry {
  round_number: number
  side: DuelSide | null
  kind: string
  text: string
  meta: Record<string, unknown>
}

export interface PublicMatchView {
  variant: RulesVariant
  round_number: number
  active_side: DuelSide
  phase: 'main' | 'finished'
  winner: DuelSide | null
  you: PublicPlayerMatchState
  opponent: PublicPlayerMatchState
  card_catalog: Record<string, CardDefinition>
  log: DuelLogEntry[]
}

export interface DuelAction {
  kind:
    | 'play_card'
    | 'assign_die_attack'
    | 'assign_die_ability'
    | 'sacrifice_dice'
    | 'trade_die_ember'
    | 'reroll_die'
    | 'block'
    | 'stop_block'
    | 'end_turn'
    | 'concede'
  hand_index?: number | null
  path?: number | null
  die_index?: number | null
  star_value?: number | null
  /** The fighter an effect is aimed at. */
  target_path?: number | null
  target_side?: DuelSide | null
  fighter_uid?: string | null
  ability_index?: number | null
  /** The own seal that makes room for a new one when all three slots are taken. */
  replace_uid?: string | null
  /** The enemy seal to break. */
  target_seal?: string | null
  /** The dice paid for a card or sacrificed for an ability. */
  dice?: number[]
  /** Only in the server's list of legal moves: every die that could pay for the card. */
  dice_options?: number[]
}

export interface DuelSummary {
  id: string
  status: 'active' | 'won' | 'lost'
  variant: RulesVariant
  player_character_id: string | null
  player_name: string
  player_portrait: string | null
  player_deck_id: string | null
  player_deck_name: string
  opponent_character_id: string | null
  opponent_name: string
  opponent_portrait: string | null
  opponent_deck_id: string | null
  opponent_deck_name: string
  opponent_skill: AiSkill
  opponent_style: AiStyle
  turns_played: number
  created_at: string | null
  finished_at: string | null
}

export interface DuelView extends DuelSummary {
  opponent_voice?: string | null
  /** The own arena it is played in; null = a plain design. */
  arena: DuelArena | null
  match: PublicMatchView
  legal_actions: DuelAction[]
  latest_banter: string | null
  /** Only on a new duel: fighter remarks were wanted but could not be written. */
  fighter_remarks_failed?: boolean
  /** The opponent's turns are picked to fit its character sheet. */
  in_character?: boolean
  /** Only on a new duel: playing in character was wanted, but no model could read the character. */
  in_character_failed?: boolean
}

export interface DuelStatsBucket {
  name: string
  wins: number
  losses: number
}

export interface DuelStats {
  total_wins: number
  total_losses: number
  by_opponent: Record<string, DuelStatsBucket>
  by_deck: Record<string, DuelStatsBucket>
}

/** A ready-made dice bag; `dice` holds preset ids. */
export interface DiceSet {
  id: string
  name: string
  dice: string[]
}

/** How far the power of both decks may lie apart; null = as far as it likes. */
export interface MatchFormat {
  id: 'open' | 'balanced'
  name: string
  hint: string
  max_power_gap: number | null
}

export interface DuelListResponse {
  active_duels: DuelSummary[]
  recent_duels: DuelSummary[]
  stats: DuelStats
  dice_presets: DieDefinition[]
  dice_sets: DiceSet[]
  match_formats: MatchFormat[]
}

export interface CreateDuelPayload {
  player_character_id?: string | null
  player_deck_id: string
  opponent_character_id: string
  opponent_deck_mode: 'deck' | 'starter' | 'random' | 'favorite'
  opponent_deck_id?: string | null
  save_favorite_deck?: boolean
  skill: AiSkill
  style: AiStyle
  variant: RulesVariant
  /** Without one any two decks may meet. */
  match_format?: MatchFormat['id']
  /** Preset ids of the dice both sides roll. */
  dice: string[]
  fighter_remarks: boolean
  /** The small model picks the opponent's turns to fit its character sheet. */
  in_character: boolean
  /** An own arena; null = a plain design. */
  arena_id?: string | null
}

export interface CardFilterState {
  search: string
  kind: string
  cost: string
  rarity: string
  keyword: string
  dieCondition: 'all' | 'die_min' | 'die_exact' | 'pair' | 'star' | 'sacrifice'
  setId: string
  imageStyle: string
  origin: string
  usage: 'all' | 'in_deck' | 'unused'
}

export type CardSortKey = 'cost' | 'power' | 'name' | 'might' | 'endurance' | 'rarity' | 'kind'

export type DeckArtQuality = 'simple' | 'advanced'

export interface DeckArtCardResult {
  card_id: string
  card_name: string
  status: 'generated' | 'skipped' | 'failed'
  image_url: string | null
  error: string | null
}

export interface DeckArtJobStatus {
  job_id: string
  user_id: string
  deck_id: string
  status: 'running' | 'completed' | 'failed' | 'cancelled'
  total: number
  completed: number
  skipped: number
  failed: number
  current_card_id: string | null
  current_card_name: string | null
  results: DeckArtCardResult[]
  error: string | null
  started_at: string
  finished_at: string | null
}

export interface GenerateDeckImagesPayload {
  image_style: string | null
  quality: DeckArtQuality
  overwrite_existing: boolean
}

export interface GenerateCardsImagesPayload {
  card_ids: string[]
  image_style: string | null
  quality: DeckArtQuality
  overwrite_existing?: boolean
}

export interface CardWritePayload {
  id?: string | null
  set_id?: string
  name: string
  kind: CardKind
  cost: number
  dice_price?: DicePrice | null
  might: number
  endurance: number
  duration?: number | null
  keywords: string[]
  abilities: AbilityBlock[]
  flavor: string
  rarity: CardRarity
  author?: string | null
  copyright?: string | null
  license?: string | null
  license_url?: string | null
  age_rating?: number | null
  version?: string
  image_style?: string | null
  image_prompt?: string | null
  /** A generated artwork draft to keep as the card's image. */
  art_draft_url?: string | null
}

/** The player's own picture for an original without artwork. */
export type PersonalArtworkPayload = Pick<CardWritePayload, 'image_prompt' | 'image_style' | 'art_draft_url'>

export interface CardIdeaPayload {
  prompt: string
  name?: string
  kind?: CardKind | null
  rarity?: CardRarity | null
}

export interface CardGeneratePayload {
  prompt: string
  name?: string
  kind?: CardKind | null
  rarity?: CardRarity | null
  min_cost?: number
  max_cost?: number
}

export interface CardDraftResponse {
  definition: CardDefinition
  budget: CardBudgetReport
}

/** The parts of an unsaved card its artwork is based on. */
export interface CardArtSubject {
  name: string
  kind: CardKind
  keywords: string[]
  flavor: string
  image_prompt: string
}

export interface DeckCoverDraftPayload extends DeckCoverSubject {
  image_style: string | null
  quality: DeckArtQuality
}

export interface CardArtDraftPayload extends CardArtSubject {
  image_style: string | null
  quality: DeckArtQuality
}
