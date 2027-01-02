import type { TtsPreferences } from './tts'
import type { RestRange } from '@/utils/restTime'

export interface ChatMessage {
  id?: string
  /** Client-side render key; stays the same when the history is reloaded after a turn. */
  _key?: string
  /** `adventure_ending`: the win / game-over card (JSON content, see AdventureEndingCard). */
  role: 'user' | 'assistant' | 'system' | 'thought' | 'license_info' | 'adventure_ending'
  content: string
  timestamp: Date
  itemIds?: string[]
  /** Scene/sequence the message belongs to; the story feed puts a divider where they change. */
  scene_id?: string | null
  sequence_id?: string | null
  /** Script narration shown verbatim (tw.story.narrate_raw): no dialogue or voice-tag parsing. */
  raw?: boolean
}

/** Character sheet snapshot pushed by the server after every action. */
/** One of the companion's abilities; `enabled: false` means it is not used in combat. */
export interface CompanionAbility {
  id: string
  name: string
  description?: string
  category: string
  cost_type: string
  cost: number
  enabled: boolean
}

/** The active companion as the hero dialog shows it (backend: companion_sheet.py). */
export interface CompanionSheet {
  id: string
  name: string
  description?: string | null
  npc_type?: string | null
  image_url?: string | null
  hp?: number | null
  max_hp?: number | null
  mana?: number | null
  max_mana?: number | null
  stamina?: number | null
  max_stamina?: number | null
  stats: Record<string, number | null>
  /** Carried items that are not equipped. */
  inventory: InventoryItem[]
  /** Only HUMANOID and BEING companions have equipment slots; animals and monsters do not. */
  can_equip?: boolean
  /** Slot -> equipped item (the protagonist's slots); empty without equipment slots. */
  equipment: Record<string, InventoryItem | null>
  /** Special actions from the editor with the player's on/off switch. */
  abilities: CompanionAbility[]
  /** Stands in the protagonist's scene. */
  present: boolean
  following: boolean
  is_defeated: boolean
  tactics: string
  banter: string
}

export interface ConsumableApplyStatusDef {
  effect_id: string
  duration_ticks?: number | null
  tick_interval_ticks?: number | null
  stacks?: number
  chance?: number
}

export interface StatusEffectDef {
  id: string
  name: string
  description?: string
  category?: string
  icon?: string
  color?: string
  duration_ticks?: number | null
  tick_interval_ticks?: number | null
  max_ticks?: number | null
  tick_mode?: 'time_ticks' | 'turns'
  stacking?: 'refresh' | 'stack' | 'ignore'
  max_stacks?: number
  on_apply_effects?: Record<string, number | string> | null
  tick_effects?: Record<string, number | string> | null
  stat_modifiers?: Record<string, number> | null
  cure_tags?: string[]
  gm_narration_hint?: string
  on_apply_script?: string
  on_tick_script?: string
  on_expire_script?: string
  on_cure_script?: string
}

export interface ActiveStatusEffect {
  id: string
  effect_id: string
  name: string
  description?: string
  category?: string
  icon?: string
  color?: string
  stacks?: number
  remaining_ticks?: number | null
  remaining_label?: string | null
  next_tick_in?: number | null
  next_tick_label?: string | null
  tick_interval_ticks?: number | null
  tick_interval_label?: string | null
  tick_mode?: 'time_ticks' | 'turns' | string
  stat_modifiers?: Record<string, number>
  ad_hoc?: boolean
}

export interface CharacterSheet {
  name: string
  /** Older snapshots name the scene `current_scene_id`. */
  current_scene_id?: string | null
  /** Auto-Speak settings of the session (Game settings). */
  tts_auto_speak?: TtsPreferences | null
  adventure_title?: string | null
  adventure_version?: string | null
  creator?: string | null
  copyright?: string | null
  license?: string | null
  license_url?: string | null
  adventure_id?: string | null
  role?: string | null
  description?: string | null
  /** The played hero's teaser (shown on its hover card instead of the description). */
  teaser?: string | null
  profile_image?: string | null
  hp: number
  max_hp?: number
  stamina: number
  max_stamina?: number
  mana: number
  max_mana?: number
  exp: number
  strength: number
  intelligence: number
  wisdom: number
  dexterity: number
  charisma: number
  armor_class: number
  stats: Record<string, number>
  inventory: InventoryItem[]
  equipment: Record<string, InventoryItem | null>
  /** The active companion's page of the hero dialog (null without a companion). */
  companion?: CompanionSheet | null
  status_effects: Array<string | ActiveStatusEffect>
  in_game_time: number  // minutes or units elapsed in-game
  /** The clock runs, so the player can skip time with /rest. */
  can_rest?: boolean
  /** Shortest and longest `/rest` in clock ticks. */
  rest_range?: RestRange | null
  start_datetime?: string | null
  time_system?: 'calendar' | 'units' | 'relative' | string
  time_config?: Record<string, any> | null
  time_per_turn?: number
  max_time_per_turn?: number | null
  gm_time_control?: boolean
  current_scene?: string | null
  scene_id?: string | null
  rule_enforcement_mode?: 'rpg' | 'story' | 'chat'
  sequence_progression_mode?: 'linear' | 'dynamic'
  adventure_tone?: string | { id?: string; name?: string } | null
  /** Author-defined dialog skin (validated server-side). */
  ui_theme?: { skin?: string | null; accent?: string | null } | null
  is_debug_enabled?: boolean
  debug_mode?: boolean
  special_actions?: SpecialAttack[]
  unlocked_actions?: string[]
  agent_active?: boolean
  agent_monkey_mode?: boolean
  agent_allow_walkthrough?: boolean
  agent_step_by_step?: boolean
  /** Pause in seconds between two Play-Agent steps in Auto mode. */
  agent_step_delay?: number
  /** In Auto mode, the next Play-Agent step waits until text-to-speech has finished. */
  agent_wait_for_tts?: boolean
  /** The Play-Agent may use the current chapter's walkthrough (unlocked with XP, or debug). */
  agent_walkthrough_unlocked?: boolean
  /** Debug-only Play-Agent options (Monkey mode) are available. */
  agent_debug_tools?: boolean
  /** How much the Play-Agent talks with characters: taciturn, normal, talkative, roleplay. */
  agent_dialogue_level?: string
  /** The player's current instruction for the Play-Agent ("" = none). */
  agent_instruction?: string
  agent_personality?: string
  agent_custom_personality?: string
  max_memory_turns?: number
  enable_history_compression?: boolean
  narration_style?: 'terse' | 'dialogue' | 'balanced' | 'rich' | 'epic' | string
  /** Dialog skin the player picked for this session; "auto" follows the adventure. */
  ui_skin?: string | null
  /** NPC chatter: adventure level, whether the adventure allows it, and the player switch. */
  npc_chatter?: { level: string; available: boolean; enabled: boolean; listen_possible?: boolean }
  /** Player switch: the narrator never voices the protagonist unless the player wrote the speech. */
  silent_protagonist?: boolean
  compressed_history?: any
}

export interface InventoryItem {
  name: string
  id?: string
  cloned_from?: string | null
  image_url?: string | null
  item_type?: string
  /** Quantity of a stack item; missing for single items. */
  stack?: { quantity: number; max: number; base_id: string } | null
  resource?: {
    label: string
    current: number
    max: number
    cost_per_use: number
    empty_message?: string
    is_empty?: boolean
  } | null
  hp?: number
  max_hp?: number
  stamina?: number
  max_stamina?: number
  mana?: number
  max_mana?: number
  stat_modifiers?: Record<string, number>
  [key: string]: unknown
}

export type SpecialCategory = 'MAGIC' | 'MELEE' | 'RANGED' | 'SOCIAL' | 'OTHER'
export type CombatStat =
  | 'hp' | 'mana' | 'stamina'
  | 'strength' | 'dexterity' | 'intelligence' | 'wisdom' | 'charisma' | 'armor_class'
export type SuccessStat = 'strength' | 'dexterity' | 'intelligence' | 'wisdom' | 'charisma'
export type TargetScope = 'SINGLE' | 'SPLASH' | 'ALL_ENEMIES'

/** Per-target outcome of an area special attack. */
export interface AreaTargetOutcome {
  id: string
  name: string
  hit?: boolean
  dc?: number
  save?: { d20: number; modifier: number; total: number; dc: number; success: boolean }
}

/** One stat change of a special attack, e.g. `{ target: 'target', stat: 'hp', amount: '-2d6' }`. */
export interface SpecialEffect {
  /** `ally`: the caster's party partner (companion for the protagonist, and vice versa). */
  target: 'target' | 'self' | 'ally'
  stat: CombatStat
  amount: string
}

/** Special attack definition as stored on the protagonist (stats) or an NPC (metadata_json). */
export interface SpecialAttack {
  id: string
  name: string
  description?: string
  action_type: 'ATTACK' | 'HEAL' | 'UTILITY'
  category?: SpecialCategory | null
  cost_type?: 'mana' | 'stamina' | null
  cost?: number | null
  mana_cost?: number
  success_stat?: SuccessStat | null
  difficulty?: number | null
  effects?: SpecialEffect[]
  /** Area of effect for `target` effects (protagonist only). */
  target_scope?: TargetScope | null
  /** SPLASH only: neighbours hit on each side of the primary target (1-2). */
  splash_radius?: number | null
  /** Area attacks only: every target saves with this stat vs `difficulty` and takes half on success. */
  save_stat?: SuccessStat | null
  /** Area attacks skip passive encounter NPCs (by default they are hit and join the fight). */
  spares_passive?: boolean | null
  damage_type?: 'FIXED' | 'ROLLED' | null
  damage_value?: string | null
  outcome_description?: string | null
  is_locked?: boolean
  unlock_condition_type?: 'READ_ITEM' | 'FIND_ITEM' | null
  unlock_condition_target?: string | null
  unlock_required_item_id?: string | null
  unlock_required_scene_id?: string | null
  unlock_required_defeated_npc_id?: string | null
  unlock_guard_expression?: string | null
  unlock_text?: string | null
  on_success_script?: string | null
  on_success_text?: string | null
  on_failure_script?: string | null
  on_failure_text?: string | null
}

/** An NPC's configurable standard attack (`metadata_json.main_attack`); needs no item. */
export interface NpcMainAttack {
  name: string
  category: 'MELEE' | 'RANGED' | 'MAGIC'
  damage_dice: string
  hit_stat: SuccessStat
  cost_type: 'mana' | 'stamina'
  cost: number
  effects: SpecialEffect[]
}

export type TalentTargetType = 'NONE' | 'NPC' | 'ITEM' | 'ANY'

/** A protagonist's non-combat talent (e.g. Mind Reading), used with "use <name>" or the Talents menu. */
export interface Talent {
  id: string
  name: string
  description: string
  target_type?: TalentTargetType | null
  cost_type?: 'mana' | 'stamina' | null
  cost?: number | null
  /** Uses per adventure; empty = unlimited. */
  max_uses?: number | null
  gm_hint?: string | null
  on_use_script?: string | null
  on_use_text?: string | null
  is_locked?: boolean
  unlock_required_item_id?: string | null
  unlock_required_scene_id?: string | null
  unlock_required_defeated_npc_id?: string | null
  unlock_guard_expression?: string | null
  unlock_text?: string | null
}

/** Special attack as normalized by the combat engine (always has cost, category and effects). */
export interface NormalizedSpecialAttack extends SpecialAttack {
  category: SpecialCategory
  cost_type: 'mana' | 'stamina'
  cost: number
  success_stat: SuccessStat
  effects: SpecialEffect[]
  targets_enemy: boolean
  target_scope: TargetScope
  splash_radius: number
  locked?: boolean
  has_unlock_guard?: boolean
}

export interface AppliedEffect {
  entity: string
  name?: string
  stat: CombatStat
  delta: number
  roll?: string
}

/** Structured payload attached to combat log entries; drives the arena animations. */
export interface CombatEventData {
  kind:
    | 'attack' | 'special' | 'initiative' | 'turn' | 'rest' | 'consume' | 'run'
    | 'event' | 'engage' | 'defeat' | 'fled' | 'victory' | 'game_over' | 'knocked_out' | 'banter'
  actor?: string | null
  /** Spoken line of a `banter` event (without the speaker name). */
  line?: string
  /** Area special attacks: scope and every combatant caught in the area. */
  scope?: TargetScope
  targets?: AreaTargetOutcome[]
  target?: string | null
  entity?: string
  label?: string
  action_name?: string
  /** Special attacks: their category. Weapon attacks: MELEE, RANGED or MAGIC (animation and sounds). */
  category?: SpecialCategory
  stat?: string
  rolled?: boolean
  d20?: number
  modifier?: number
  total?: number
  dc?: number
  success?: boolean
  crit?: boolean
  fumble?: boolean
  cost?: { type: 'mana' | 'stamina'; amount: number }
  effects?: AppliedEffect[]
  order?: InitiativeEntry[]
  round?: number
  xp?: number
}

export interface CombatLogEntry {
  round: number
  type: string
  text: string
  timestamp?: string
  data?: CombatEventData
}

export interface InitiativeEntry {
  id: string
  name: string
  roll: number
  bonus: number
  total: number
}

export interface CombatantState {
  id: string
  name: string
  image_url?: string | null
  hp: number
  max_hp?: number
  stamina?: number
  max_stamina?: number
  mana?: number
  max_mana?: number
  ac?: number
  stats?: Partial<Record<SuccessStat, number>>
  modifiers?: Partial<Record<CombatStat, number>>
}

export interface CombatEnemyState extends CombatantState {
  armor_mod?: number
  dexterity_mod?: number
  inventory?: InventoryItem[]
  /** Combat group tag: NPCs sharing it join each other's fights. */
  combat_group?: string | null
  /** When the NPC joins a fight it was not attacked in. */
  assist_mode?: 'GROUP' | 'ANYONE' | 'NEVER'
  engaged?: boolean
  defeated?: boolean
  fled?: boolean
  special_actions?: NormalizedSpecialAttack[]
}

export interface CombatPlayerState extends CombatantState {
  special_actions?: NormalizedSpecialAttack[]
}

/** A companion on the protagonist's side; `downed` at 0 HP until the fight ends. */
export interface CombatPartyMember extends CombatEnemyState {
  downed?: boolean
  tactics?: string
  /** Enemy the protagonist marked: the companion attacks only this one. */
  mark_id?: string | null
}

export interface CombatState {
  active: boolean
  round: number
  turn: 'player' | 'enemy'
  active_actor?: string | null
  player: CombatPlayerState
  /** Current target (kept for single-enemy consumers). */
  enemy: CombatEnemyState
  enemies?: CombatEnemyState[]
  /** The protagonist's companion fighting on their side (backend: combat/party.py). */
  party?: CombatPartyMember[]
  target_id?: string | null
  initiative?: InitiativeEntry[]
  turn_index?: number
  xp_gained?: number
  loot_pending?: boolean
  loot_items?: InventoryItem[]
  outcome?: string | null
  status_note?: string | null
  log?: CombatLogEntry[]
}

/** What a dice check asks for and how likely it is (`engine/checks/core.py`). */
export interface CheckOdds {
  stat: string
  difficulty: string
  target: number
  attribute: number
  bonus: number
  bonuses: { label: string; value: number }[]
  /** Chance of a full success in percent; `narrow_chance` comes on top. */
  chance: number
  narrow_chance: number
}

export type CheckGrade = 'critical' | 'success' | 'narrow' | 'failure' | 'fumble'

/** A rolled dice check. */
export interface CheckResult extends CheckOdds {
  roll: number
  total: number
  grade: CheckGrade
  success: boolean
}

/** One answer of a script-opened choice dialog; `index` is the author-defined option position. */
export interface DialogOption {
  index: number
  label: string
  /** The dice decide whether this answer works. */
  check?: CheckOdds
  /** The check failed and nothing changed since: not available right now. */
  locked?: boolean
}

/** Choice dialog opened by a script (`tw.dialog.choose`) that awaits the player's answer. */
export interface PendingDialog {
  id: string
  prompt: string
  speaker?: string | null
  /** The prompt as the speaker's line in the story feed; null keeps it in the choice panel. */
  line?: string | null
  options: DialogOption[]
}

/** One slide of a cut-scene as the player sees it. */
export interface CutsceneSlide {
  id: string
  /** Shown one after another over the slide's picture. */
  passages: string[]
  image_url?: string | null
}

/** The next cut-scene to show (`cutscene` of `GET /chat` and of the pre-narration event). */
export interface Cutscene {
  /** Confirms this showing with `POST /{game_id}/cutscene/seen`. */
  token: string
  id: string
  title?: string
  slides: CutsceneSlide[]
  audio?: { id: string, url: string } | null
}

/** A cut-scene of the adventure's library as the editor stores it (`AdventureTemplate.cutscenes`). */
export interface CutsceneDefinition {
  id: string
  title: string
  audio_track_id?: string | null
  /** Overrides the adventure's image style for the slide images; empty = the adventure's style. */
  image_style?: string
  slides: CutsceneDefinitionSlide[]
}

export interface CutsceneDefinitionSlide {
  id: string
  /** Text passages shown one after another over the same picture. */
  passages: string[]
  image_url?: string | null
  image_prompt?: string
}

/** What a chapter banner in the story feed shows (`sequence_details` of `GET /chat`). */
export interface SequenceDetail {
  title: string
  order?: number | null
  description?: string | null
  dynamic?: boolean
}

/** Script audio (`tw.audio`) of the session, from `GET /chat`. */
export interface AudioNowPlaying {
  id: string
  name?: string | null
  status: 'pending' | 'ready' | 'failed'
  url?: string | null
  error?: string | null
  loop: boolean
  /** Cross-fade length in seconds. */
  fade: number
  /** Volume of this playback only (0..1), from tw.audio.play(volume=...). */
  volume?: number
  /** Who chose the track: a script (tw.audio), the scene's loop, the main theme or the player's own music. */
  source?: 'script' | 'scene' | 'theme' | 'player'
  /** False: an open fight does not lower this track (the player's own combat playlist plays). */
  duck?: boolean
}

export interface AudioSnapshot {
  /** False when the admin switched audio generation off; rendered audio still plays. */
  enabled: boolean
  rev: number
  /** Script volume 0..1, multiplied with the player's own audio volume. */
  volume: number
  now: AudioNowPlaying | null
  /** A script silenced the audio on purpose (tw.audio.stop()); the player's own music stays quiet too. */
  silenced?: boolean
  /** tw.audio.stop_speech(): fade out the TTS when `rev` changes (`fade` in seconds). */
  speech_stop?: { rev: number; fade: number }
}

export interface MapNode {
  id: string
  label: string
  description?: string
  image_url?: string | null
  [key: string]: unknown
}

export interface MapEdge {
  from: string
  to: string
  label?: string
  is_locked?: boolean
  [key: string]: unknown
}

export interface WorldMapData {
  nodes: Record<string, MapNode>
  edges: MapEdge[]
  current_scene_id: string | null
  /** World sections (regions) the player discovered; empty without regions. */
  sections?: MapRegion[]
  /** Links between discovered regions (known exits between their scenes). */
  section_links?: MapRegionLink[]
  current_section_id?: string | null
  /** Drawn world map behind the regions (a grid of image tiles), if the author made one. */
  world_map_layout?: MapLayout | null
}

/** The drawn world map: a grid of 16:9 image tiles (AdventureTemplate.world_map_layout). */
export interface MapLayout {
  cols: number
  rows: number
  tiles: Array<{ col: number; row: number; url: string }>
}

export interface MapRegion {
  id: string
  label: string
  description: string
  map_x: number
  map_y: number
  /** visited: a scene of it was entered; revealed: only seen behind a revealed exit. */
  discovery: 'visited' | 'revealed'
}

export interface MapRegionLink {
  from: string
  to: string
  is_locked: boolean
}

/** A region offered to a running session (GET /adventures/{game}/expansion). */
export interface RegionSummary {
  id: string
  label: string
  description: string
}

/** A fast travel point as GET /adventures/{game}/travel/options returns it. */
export interface TravelPoint {
  scene_id: string
  label: string
  section_id: string | null
  available: boolean
  reason: string
  minutes: number
  hops: number
  solo_passage: boolean
}

export interface TravelOptions {
  /** Why fast travel is not possible right now; empty when it is. */
  blocked: string
  points: TravelPoint[]
}

/** Summary of a game session returned by GET /api/adventures. */
export interface GameSession {
  game_id: string
  /** Null once the session's adventure was deleted. */
  template_id?: string | null
  adventure_id: string | null
  avatar_id: string
  profile_image?: string | null
  adventure_title: string
  creator?: string | null
  adventure_version?: string | null
  image_url: string | null
  scene_id: string
  current_scene_name?: string | null
  /** Title of the session's active sequence (chapter); null when the adventure has none. */
  current_sequence_name?: string | null
  in_game_time: number
  is_paused: boolean
  is_ready: boolean
  creation_status?: string | null
  creation_error?: string | null
  progress?: number
  quest_count?: number
  completed_quest_count?: number
  award_count?: number
  earned_award_count?: number
  created_at?: string
  /** When the player last opened this session; falls back to created_at when missing. */
  last_played_at?: string | null
  status?: 'active' | 'archived' | 'completed' | 'game_over' | null
  status_note?: string | null
  copied_from_id?: string | null
  max_memory_turns?: number
  enable_history_compression?: boolean
  silent_protagonist?: boolean
  narration_style?: 'terse' | 'dialogue' | 'balanced' | 'rich' | 'epic' | string
  is_legacy_format?: boolean
  rule_enforcement_mode?: 'rpg' | 'story' | 'chat' | string
  sequence_progression_mode?: 'linear' | 'dynamic'
  selected_image_styles?: CatalogTile[] | any[]
  selected_tone?: CatalogTile | string | null
}

export interface WorldMemory {
  description: string
  emotion?: 'positive' | 'negative' | 'neutral'
  scope?: 'local' | 'global'
  npc_id?: string
  scene_id?: string
  [key: string]: unknown
}

export interface SessionCheckpoint {
  id: string
  session_id: string
  message_index: number
  trigger_reason:
    | 'SCENE_CHANGE'
    | 'SEQUENCE_CHANGE'
    | 'QUEST_UPDATE'
    | 'AWARD_GRANTED'
    | 'MANUAL_SAVE'
    | 'SCRIPT_SAVE'
  title: string
  created_at: string
}

export interface RestoreCheckpointResult {
  status: 'restored'
  checkpoint_id: string
  deleted_messages: number
}

export interface AdventureTemplateSummary {
  template_id: string
  title: string
  teaser?: string | null
  version?: string | null
  creator?: string | null
  copyright?: string | null
  license?: string | null
  license_url?: string | null
  /** YouTube video opened by the card's Trailer button. */
  trailer_url?: string | null
  /** Short note on the corner ribbon of the card, e.g. "In development". */
  banner_text?: string | null
  age_rating?: number | null
  content_warnings?: string[]
  image_url: string | null
  is_ready: boolean
  creation_status?: string | null
  creation_error?: string | null
  selected_tone?: CatalogTile | string | null
  selected_image_styles?: CatalogTile[] | any[]
  rule_enforcement_mode?: 'rpg' | 'story' | 'chat' | string
  sequence_progression_mode?: 'linear' | 'dynamic'
  progress?: number
  quest_count?: number
  completed_quest_count?: number
  active_game_id?: string | null
  has_active_session?: boolean
  /** Last time the session behind active_game_id was opened. */
  last_played_at?: string | null
  /** The adventure's title track (optional), played while the library tile is hovered. */
  preview_audio_url?: string | null
  is_paused?: boolean
  scene_id?: string | null
  current_scene_name?: string | null
  cover_source_adventure_id?: string | null
  cover_source_adventure_name?: string | null
  /** Stable adventure id (manifest origin_id); matches the Adventure Library entry id. */
  origin_id?: string | null
  has_update?: boolean
  available_version?: string | null
  /** Where the update comes from: a local /adventures file or the Adventure Library. */
  update_source?: 'local' | 'library' | null
  has_sequences?: boolean
  is_legacy_format?: boolean
  /** Manifest format below 1.3.1: still playable, shown as deprecated. */
  is_deprecated?: boolean
  /** Manifest format version stored in the adventure (e.g. "1.3.1"). */
  format_version?: string | null
  /** Manifest newer than this engine build: playable after an explicit confirmation. */
  engine_outdated?: boolean
  can_start?: boolean
}

/** Payload for creating a new adventure. */
export interface CreateAdventurePayload {
  id?: string
  title: string
  context?: string
  version?: string
  creator?: string | null
  copyright?: string | null
  license?: string | null
  age_rating?: number | null
  content_warnings?: string[]
  image_url?: string | null
  strict_rules?: boolean
  rule_enforcement_mode?: 'rpg' | 'story' | 'chat'
  generate_npc_images?: boolean
  generate_item_images?: boolean
  generate_scene_images?: boolean
  automatic_npc_voice_assignment?: boolean
  selected_image_styles?: CatalogTile[]
  selected_tone?: CatalogTile | string | null
  min_scenes?: number | null
  max_scenes?: number | null
  min_items?: number | null
  max_items?: number | null
  container_generation_enabled?: boolean
  scripts_generation_enabled?: boolean
  min_containers?: number | null
  max_containers?: number | null
  text_log_generation_enabled?: boolean
  min_text_logs?: number | null
  max_text_logs?: number | null
  clock_enabled?: boolean
  heartbeat_enabled?: boolean
  automatic_cover_generation?: boolean
  time_system?: 'calendar' | 'units' | 'relative' | string
  time_config?: Record<string, any> | null
  time_per_turn?: number
  pacing_minutes?: number
  max_time_per_turn?: number | null
  gm_time_control?: boolean
  /** At 0 HP: `{ on_zero_hp: 'game_over' | 'respawn', respawn_hp_percent }`. */
  game_over_rules?: Record<string, unknown> | null
  npc_conversations?: Record<string, unknown> | null
  features?: Record<string, string> | null
  pacing?: Record<string, unknown>
  original_manifest?: Record<string, unknown>
  award_generation_enabled?: boolean
  min_awards?: number
  max_awards?: number
  allow_dynamic_items?: boolean
  can_damage_npcs?: boolean
  npcs_can_damage_protagonist?: boolean
  cover_source_adventure_id?: string
  cover_source_adventure_name?: string
  cover_similarity_percent?: number
  allow_reuse_source_assets?: boolean
  skip_generation?: boolean
  max_memory_turns?: number
}

export interface CatalogTile {
  id: string
  name: string
  description?: string
  instruction?: string
  image_url?: string | null
}

export interface StoryIdeaSuggestionPayload {
  title?: string
  story_idea?: string
  selected_tone?: CatalogTile | null
  rule_enforcement_mode?: 'rpg' | 'story' | 'chat'
  language?: string
}

export interface StoryIdeaSuggestionResponse {
  title: string
  story_idea: string
}

export interface BlueprintIssue {
  line: number
  message: string
  severity: 'error' | 'warning'
}

export interface BlueprintValidationResult {
  has_tags: boolean
  errors: BlueprintIssue[]
  warnings: BlueprintIssue[]
  counts: Record<string, number>
}

export interface GeneratorSurprisePresetPayload {
  available_tones?: string[]
  available_styles?: string[]
  language?: string
}

export interface GeneratorSurprisePresetResponse {
  title: string
  story_idea: string
  selected_tone?: string | null
  selected_style?: string | null
  rule_enforcement_mode: 'rpg' | 'story' | 'chat'
  generation_strictness?: 'strict' | 'creative'
  generate_scene_images: boolean
  generate_npc_images: boolean
  generate_item_images: boolean
  clock_enabled: boolean
  time_system: 'calendar' | 'units'
  day_label: string
  initial_day: number
  start_time: string
  time_format: '24h' | '12h'
  pacing_minutes: number
  unit_name: string
  initial_units: number
  units_per_turn: number
  min_scenes?: number | null
  max_scenes?: number | null
  min_quests?: number | null
  max_quests?: number | null
}

/** Minimal import payload type for .ADV files (frontend-side). */
export interface AdventureImportPayload {
  version: string
  creator?: string
  copyright?: string
  license?: string
  id?: string
  title: string
  subtitle?: string
  description?: string
  story_idea?: string
  tone?: string
  image_style?: string
  // optional lists are free-form on the frontend
  characters?: any[]
  scenes?: any[]
  items?: any[]
  objects?: any[]
  protagonist?: any
  pacing?: {
    scene_length?: 'short' | 'normal' | 'long'
    event_frequency?: 'low' | 'normal' | 'high'
    notes?: string
  }
  time_per_turn?: number
  max_memory_turns?: number
  start_date?: string
  start_time?: string
  start_datetime?: string
  metadata?: Record<string, unknown>
  generate_npc_images?: boolean
  generate_item_images?: boolean
  automatic_cover_generation?: boolean
}

/** WebSocket message types received from the server. */
export type WsIncoming =
  | { role: 'assistant' | 'system' | 'thought'; content: string }
  | { type: 'sheet_update'; data: CharacterSheet }
  | { type: 'game_over'; reason: string }
  | { type: 'map_update'; map_data?: WorldMapData }
  | { type: 'image_update'; url: string }

export interface Award {
  key: string
  title: string
  description: string
  tier: 'bronze' | 'silver' | 'gold' | 'negative'
  requirement: string
  is_earned?: boolean
}

export interface EarnedAward extends Award {
  adventure_id: string
  adventure_title: string
  session_id: string
  earned_at: string
}

/** One ranked player on the leaderboard (backend/api/routes/leaderboard_api.py). */
export interface LeaderboardEntry {
  id: string
  username: string
  profile_image_url?: string | null
  bio?: string | null
  rank: number
  total_xp: number
  completed_quests: number
  failed_quests: number
  total_awards: number
  adventure_count: number
  earned_awards: EarnedAward[]
}

export interface LeaderboardResponse {
  players: LeaderboardEntry[]
  total_players: number
}


/** A voice from the curated ElevenLabs voice list (backend/core/elevenlabs_voices.json). */
export interface TtsVoice {
  id: string
  name: string
  gender: string | null
  age: string
  accent: string
  description: string
  good_for: string[]
  /** Suggested voices for Google TTS / OpenAI-compatible servers (voice list defaults). */
  google_voice?: string
  openai_compatible_voice?: string
}

/** Model ids of an OpenAI-compatible speech server (GET {base}/models). */
export interface SpeechModelList {
  base_url: string
  models: string[]
}

/**
 * Voices of an OpenAI-compatible speech server. `suggested` = OpenAI's voice names (OpenAI
 * models only); `none` = no list, leave the voice empty for the model's default voice.
 */
export interface SpeechVoiceList {
  base_url: string
  source: 'server' | 'model' | 'suggested' | 'none'
  voices: string[]
}

export interface TtsVoiceList {
  provider: string
  /** ElevenLabs always; Google / OpenAI-compatible once the admin mapped at least one voice. */
  supports_npc_voices: boolean
  /** List voice id -> voice the provider speaks; missing voices use the narrator voice. */
  provider_voices?: Record<string, string>
  /** Retired ElevenLabs id -> its successor; characters may still store the old id. */
  replaced_voices?: Record<string, string>
  voices: TtsVoice[]
}

/** One row of the admin voice mapping table (empty cell = narrator voice). */
export interface VoiceMapRow {
  id: string
  name: string
  gender: string | null
  age: string
  accent: string
  description: string
  good_for?: string[]
  best_for?: string[]
  elevenlabs: string
  google: string
  custom_openai: string
  /** The voice list's suggestion for the cell ("" = none). */
  suggested_google: string
  suggested_custom_openai: string
}

export interface VoiceMapTable {
  items: VoiceMapRow[]
  google_voices: Array<{ name: string; gender?: string | null; description?: string | null }>
}

export interface VoiceMapImportResult {
  items: VoiceMapRow[]
  matched: number
  unknown: string[]
  errors: string[]
}

export type VoiceMapFileFormat = 'csv' | 'json'
