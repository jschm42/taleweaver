import type { ItemStackSettings } from '@/composables/editor/useItemStackForm'
import type { AuthoredCheck } from '@/components/editor/checks/checkTypes'
import type { ConversationTopic, NpcRelation } from '@/components/editor/entity/npcConversationTypes'
import type { RoutineWindow } from '@/components/editor/entity/npcRoutineTypes'
import type { ExitAccess } from '@/components/editor/exitAccessTypes'
import type { SceneSpawner } from '@/components/editor/spawners/spawnerTypes'
import { API_BASE, authHeaders } from '@/services/http'
import type { ConsumableApplyStatusDef } from '@/types'
import type { TimeSkipConfig } from '@/utils/restSettings'

export interface EntityEditData {
  target_type: string
  /** Items: the story depends on it (never given away or taken by the GM). */
  quest_item?: boolean
  switch_disabled_states?: string[]
  switch_status_text?: string
  on_success_script?: string
  on_failure_script?: string
  on_items_added_script?: string
  on_items_added_text?: string
  on_items_removed_script?: string
  on_items_removed_text?: string
  /** Containers: item count bounds. */
  min_items?: number | null
  max_items?: number | null
  craft_guard_expression?: string
  on_craft_success_script?: string
  on_craft_success_text?: string
  on_craft_failure_script?: string
  on_craft_failure_text?: string
  on_read_script?: string
  on_read_text?: string
  apply_status_effects?: ConsumableApplyStatusDef[]
  cure_status_effects?: string[]
  cure_categories?: string[]
  cure_tags?: string[]
  on_consume_script?: string
  on_consume_text?: string
  /** NPC kind (HUMANOID, BEING, ANIMAL, MONSTER). */
  npc_type?: string
  target_id: string
  new_id?: string
  name?: string
  teaser?: string
  description?: string
  voice?: string
  hp?: number
  stamina?: number
  mana?: number
  goal?: string
  character?: string
  appearance?: string
  is_killable?: boolean
  moveable?: boolean
  allowed_scenes?: string[]
  notes?: string
  item_type?: string
  is_portable?: boolean
  locked?: boolean
  /** Exits: the target scene is known from the start. */
  revealed?: boolean
  /** Exits: false makes a solo passage (the companion stays behind). */
  companions_allowed?: boolean
  /** Scenes: revival point for the respawn mode. */
  is_respawn_point?: boolean
  /** Scenes: world section (region) id; '' takes the scene out of its section. */
  section_id?: string
  /** Scenes: fast travel point and how it is unlocked. */
  is_fast_travel_point?: boolean
  fast_travel_unlock?: 'visit' | 'script'
  /** Exits: in-game minutes the way takes (0 = none) and how the journey is described. */
  travel_minutes?: number
  travel_label?: string
  /** Exits: opening hours and "NPC present" rule; {} = always open. */
  access?: ExitAccess
  /** Scenes: copies of an NPC that fill the scene on their own; [] removes them. */
  spawners?: SceneSpawner[]
  /** Scenes, containers and characters: all item stacks that lie there. */
  held_stacks?: { item_id: string; quantity: number; hidden: boolean }[]
  /** Dice checks of a scene, exit, character or item; [] removes them. */
  checks?: AuthoredCheck[]
  red_lines?: string[]
  code_to_unlock?: string
  item_to_unlock?: string
  rule_to_unlock?: string
  exit_type?: 'one_way' | 'bidirectional'
  dynamic_zone?: Record<string, any> | null
  inventory?: any[]
  text_log_content?: string
  text_log_format?: string
  wearable_slots?: string[]
  combination_ingredients?: string[]
  result_item_ids?: string[]
  kept_ingredients?: string[]
  reveal_rule?: string | null
  is_hidden?: boolean | null
  spatial_position?: string | null
  reveals_item_id?: string | null
  pickup_trigger_mode?: string
  pickup_trigger_cue?: string
  switch_states?: string[] | null
  switch_state_labels?: Record<string, string> | null
  switch_initial_state?: string | null
  switch_transitions?: any[] | null
  action_guards?: Record<string, { expression: string; fail_message?: string }> | null
  resource?: { label: string; max: number; current: number; cost_per_use: number; empty_message?: string } | null
  time_skip?: TimeSkipConfig | null
  on_depleted_script?: string | null
  on_depleted_text?: string | null
  /** One item with a quantity, spread over places. */
  stack?: ItemStackSettings | null
  on_stack_added_script?: string | null
  on_stack_added_text?: string | null
  on_stack_removed_script?: string | null
  on_stack_removed_text?: string | null
  on_stack_empty_script?: string | null
  on_stack_empty_text?: string | null
  tags?: string[] | null
  effects?: Record<string, any> | null
  stat_modifier_strength?: number | null
  stat_modifier_dexterity?: number | null
  stat_modifier_intelligence?: number | null
  stat_modifier_wisdom?: number | null
  stat_modifier_charisma?: number | null
  stat_modifier_armor_class?: number | null
  current_scene_id?: string
  strength?: number
  intelligence?: number
  wisdom?: number
  dexterity?: number
  charisma?: number
  armor_class?: number
  exp?: number
  equipment?: Record<string, any> | null
  decorative_objects?: string[]
  on_pickup_script?: string | null
  on_pickup_text?: string | null
  on_drop_script?: string | null
  on_drop_text?: string | null
  on_equip_script?: string | null
  on_equip_text?: string | null
  on_unequip_script?: string | null
  on_unequip_text?: string | null
  on_enter_scene_script?: string | null
  on_enter_scene_text?: string | null
  on_leave_scene_script?: string | null
  on_leave_scene_text?: string | null
  helpers_script?: string | null
  on_open_exit_script?: string | null
  on_open_exit_text?: string | null
  on_exit_used_script?: string | null
  on_exit_used_text?: string | null
  unlock_expression?: string | null
  on_unlock_success_script?: string | null
  on_unlock_success_text?: string | null
  on_unlock_failure_script?: string | null
  on_unlock_failure_text?: string | null
  on_defeat_script?: string | null
  on_defeat_text?: string | null
  on_protagonist_enters_scene_script?: string | null
  on_protagonist_enters_scene_text?: string | null
  on_receive_item_script?: string | null
  on_receive_item_text?: string | null
  on_recruit_success_script?: string | null
  on_recruit_success_text?: string | null
  on_recruit_failure_script?: string | null
  on_recruit_failure_text?: string | null
  reveal_guard_expression?: string | null
  memory_slots?: number | null
  /** Start attitude towards the hero, -2 to 2; '' removes it. */
  attitude?: number | '' | null
  relations?: NpcRelation[]
  chatty?: boolean
  conversation_topics?: ConversationTopic[]
  routine?: RoutineWindow[]
  stay_while_engaged?: boolean
  /** Pool NPC: never appears itself, only its copies. */
  is_template?: boolean
  on_interact_script?: string | null
  on_interact_text?: string | null
}

export interface SceneCreateData {
  scene_id: string
  label: string
  description: string
  image_url?: string
  decorative_objects?: string[]
  dynamic_zone?: Record<string, any> | null
}

export interface ExitCreateData {
  from_scene_id: string
  to_scene_id: string
  label: string
  /** In-game minutes the way takes (a long journey between regions). */
  travel_minutes?: number | null
  travel_label?: string
  access?: ExitAccess
  exit_type?: 'one_way' | 'bidirectional'
  is_locked?: boolean
  is_revealed?: boolean
  companions_allowed?: boolean
  lock_description?: string
  code_to_unlock?: string
  item_to_unlock?: string
  rule_to_unlock?: string
  unlock_expression?: string | null
  on_open_exit_script?: string | null
  on_open_exit_text?: string | null
  on_exit_used_script?: string | null
  on_exit_used_text?: string | null
  on_unlock_success_script?: string | null
  on_unlock_success_text?: string | null
  on_unlock_failure_script?: string | null
  on_unlock_failure_text?: string | null
  dynamic_zone?: Record<string, any> | null
}

/** A usable object suggested for a scene (backend: engine/world/scene_furnishing.py). */
export interface SuggestedObject {
  name: string
  description: string
  item_type: 'DEFAULT' | 'CONTAINER'
  is_portable: boolean
  appearance: string
}

export interface SceneFurnishing {
  decorations: string[]
  objects: SuggestedObject[]
}

export interface EntityCreateData {
  entity_id: string
  is_hidden?: boolean
  reveal_rule?: string
  spatial_position?: string
  /** NPC kind (HUMANOID, BEING, ANIMAL, MONSTER). */
  npc_type?: string
  entity_type: 'NPC' | 'OBJECT'
  scene_id: string
  name: string
  description: string
  image_url?: string
  item_type?: string
  is_portable?: boolean
  goal?: string
  character?: string
  appearance?: string
  hp?: number
  stamina?: number
  mana?: number
  is_killable?: boolean
  moveable?: boolean
  allowed_scenes?: string[]
  notes?: string
  metadata_json?: Record<string, any>
  wearable_slots?: string[]
  combination_ingredients?: string[]
  result_item_ids?: string[]
  kept_ingredients?: string[]
  stat_modifier_strength?: number
  stat_modifier_dexterity?: number
  stat_modifier_intelligence?: number
  stat_modifier_wisdom?: number
  stat_modifier_charisma?: number
  stat_modifier_armor_class?: number
  inventory?: any[]
  on_pickup_script?: string
  on_pickup_text?: string
  on_drop_script?: string
  on_drop_text?: string
  on_equip_script?: string
  on_equip_text?: string
  on_unequip_script?: string
  on_unequip_text?: string
  on_defeat_script?: string
  on_defeat_text?: string
  on_protagonist_enters_scene_script?: string
  on_protagonist_enters_scene_text?: string
  on_receive_item_script?: string
  on_receive_item_text?: string
  on_recruit_success_script?: string
  on_recruit_success_text?: string
  on_recruit_failure_script?: string
  on_recruit_failure_text?: string
  reveal_guard_expression?: string
  on_interact_script?: string
  on_interact_text?: string
  action_guards?: Record<string, { expression: string; fail_message?: string }> | null
  resource?: { label: string; max: number; current: number; cost_per_use: number; empty_message?: string } | null
  time_skip?: TimeSkipConfig | null
  on_depleted_script?: string | null
  on_depleted_text?: string | null
  /** One item with a quantity, spread over places. */
  stack?: ItemStackSettings | null
  on_stack_added_script?: string | null
  on_stack_added_text?: string | null
  on_stack_removed_script?: string | null
  on_stack_removed_text?: string | null
  on_stack_empty_script?: string | null
  on_stack_empty_text?: string | null
  tags?: string[] | null
}

export interface QuestCreateData {
  id: string
  title: string
  description?: string
  goal?: string
  impact?: string
  exp_reward?: number
  is_main?: boolean
}

export interface AwardCreateData {
  key: string
  title: string
  description?: string
  tier?: 'bronze' | 'silver' | 'gold' | 'negative'
  requirement?: string
  is_earned?: boolean
}

export type EntityBundleKind = 'protagonist' | 'npc' | 'item'

export interface EntityBundleImportResult {
  kind: EntityBundleKind
  entity_id: string
  name: string
  has_image: boolean
  warnings: string[]
}

/**
 * Service for entity editing operations
 */
export const entityService = {
  async saveEntityText(adventureId: string, data: EntityEditData): Promise<void> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/entity`, {
      method: 'PATCH',
      headers: authHeaders(true),
      body: JSON.stringify(data),
    })
    if (!res.ok) {
      const respData = await res.json()
      throw new Error(respData.detail || 'Failed to save entity text')
    }
  },

  async cloneEntity(adventureId: string, entityId: string): Promise<{ new_id: string; source_id: string }> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/entity/${encodeURIComponent(entityId)}/clone`, {
      method: 'POST',
      headers: authHeaders(true),
    })
    if (!res.ok) {
      const data = await res.json()
      throw new Error(data.detail || 'Failed to clone entity')
    }
    const payload = await res.json()
    return { new_id: payload.new_id, source_id: payload.source_id }
  },

  /** Downloads a character (`entityId` = character id), NPC, or item incl. its image as a .twe bundle. */
  async exportEntityBundle(adventureId: string, kind: EntityBundleKind, entityId?: string): Promise<Blob> {
    const path = kind === 'protagonist'
      ? `protagonist${entityId ? `?character_id=${encodeURIComponent(entityId)}` : ''}`
      : `entity/${encodeURIComponent(entityId || '')}`
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/transfer/${path}`, {
      headers: authHeaders(),
    })
    if (!res.ok) {
      const data = await res.json().catch(() => ({}))
      throw new Error(data.detail || 'Failed to export entity')
    }
    return await res.blob()
  },

  /**
   * Imports a .twe bundle. NPCs/items are added; a protagonist bundle replaces the profile of
   * the character `characterId`. `targetSceneId` places an NPC or item in that scene.
   */
  async importEntityBundle(adventureId: string, file: File, expectedKind: EntityBundleKind, targetSceneId?: string, characterId?: string): Promise<EntityBundleImportResult> {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('expected_kind', expectedKind)
    if (targetSceneId) formData.append('target_scene_id', targetSceneId)
    if (characterId) formData.append('character_id', characterId)
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/transfer/import`, {
      method: 'POST',
      headers: authHeaders(),
      body: formData,
    })
    if (!res.ok) {
      const data = await res.json().catch(() => ({}))
      throw new Error(data.detail || 'Failed to import entity')
    }
    return await res.json()
  },

  async generateTraits(adventureId: string, name: string, description: string, targetType: string, targetField?: 'goal' | 'character'): Promise<{ goal: string, character: string }> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/generate-traits`, {
      method: 'POST',
      headers: authHeaders(true),
      body: JSON.stringify({
        name,
        description,
        target_type: targetType,
        target_field: targetField
      }),
    })
    if (!res.ok) {
      const data = await res.json()
      throw new Error(data.detail || 'Failed to generate traits')
    }
    return await res.json()
  },

  async generateBiography(adventureId: string, name: string, goal: string, character: string, targetType: 'npc' | 'protagonist', adventureTheme?: string): Promise<{ description: string }> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/generate-biography`, {
      method: 'POST',
      headers: authHeaders(true),
      body: JSON.stringify({
        name,
        goal,
        character,
        target_type: targetType,
        adventure_theme: adventureTheme
      }),
    })
    if (!res.ok) {
      const data = await res.json()
      throw new Error(data.detail || 'Failed to generate biography')
    }
    return await res.json()
  },

  async generateSceneDescription(adventureId: string, name: string, adventureTheme?: string): Promise<{ description: string }> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/generate-scene-description`, {
      method: 'POST',
      headers: authHeaders(true),
      body: JSON.stringify({
        name,
        adventure_theme: adventureTheme
      }),
    })
    if (!res.ok) {
      const data = await res.json()
      throw new Error(data.detail || 'Failed to generate scene description')
    }
    return await res.json()
  },

  /** Suggests decorations and optional usable objects for a scene; nothing is stored. */
  async furnishScene(adventureId: string, sceneId: string, includeObjects: boolean): Promise<SceneFurnishing> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/scenes/${encodeURIComponent(sceneId)}/furnish`, {
      method: 'POST',
      headers: authHeaders(true),
      body: JSON.stringify({ include_objects: includeObjects }),
    })
    if (!res.ok) {
      const data = await res.json().catch(() => ({}))
      throw new Error(data.detail || 'Failed to furnish the scene')
    }
    return await res.json()
  },

  async generateQuestDescription(adventureId: string, title: string, isMain: boolean, otherQuests: any[]): Promise<{ description: string }> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/generate-quest-description`, {
      method: 'POST',
      headers: authHeaders(true),
      body: JSON.stringify({
        title,
        is_main: isMain,
        other_quests: otherQuests
      }),
    })
    if (!res.ok) {
      const data = await res.json()
      throw new Error(data.detail || 'Failed to generate quest description')
    }
    return await res.json()
  },

  async generateNewQuest(adventureId: string, isMain: boolean, otherQuests: any[]): Promise<{ title: string, description: string }> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/generate-new-quest`, {
      method: 'POST',
      headers: authHeaders(true),
      body: JSON.stringify({
        is_main: isMain,
        other_quests: otherQuests
      }),
    })
    if (!res.ok) {
      const data = await res.json()
      throw new Error(data.detail || 'Failed to generate new quest')
    }
    return await res.json()
  },

  async createScene(adventureId: string, data: SceneCreateData): Promise<any> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/scene`, {
      method: 'POST',
      headers: authHeaders(true),
      body: JSON.stringify(data),
    })
    if (!res.ok) {
      const payload = await res.json()
      throw new Error(payload.detail || 'Failed to create scene')
    }
    return await res.json()
  },

  async deleteScene(adventureId: string, sceneId: string): Promise<void> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/scene/${encodeURIComponent(sceneId)}`, {
      method: 'DELETE',
      headers: authHeaders(false),
    })
    if (!res.ok) {
      const payload = await res.json()
      throw new Error(payload.detail || 'Failed to delete scene')
    }
  },

  async createExit(adventureId: string, data: ExitCreateData): Promise<any> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/exit`, {
      method: 'POST',
      headers: authHeaders(true),
      body: JSON.stringify(data),
    })
    if (!res.ok) {
      const payload = await res.json()
      throw new Error(payload.detail || 'Failed to create exit')
    }
    return await res.json()
  },

  async deleteExit(adventureId: string, exitId: string): Promise<void> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/exit/${encodeURIComponent(exitId)}`, {
      method: 'DELETE',
      headers: authHeaders(false),
    })
    if (!res.ok) {
      const payload = await res.json()
      throw new Error(payload.detail || 'Failed to delete exit')
    }
  },

  async createEntity(adventureId: string, data: EntityCreateData): Promise<any> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/entity`, {
      method: 'POST',
      headers: authHeaders(true),
      body: JSON.stringify(data),
    })
    if (!res.ok) {
      const payload = await res.json()
      throw new Error(payload.detail || 'Failed to create entity')
    }
    return await res.json()
  },

  async deleteEntity(adventureId: string, entityId: string): Promise<void> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/entity/${encodeURIComponent(entityId)}`, {
      method: 'DELETE',
      headers: authHeaders(false),
    })
    if (!res.ok) {
      const payload = await res.json()
      throw new Error(payload.detail || 'Failed to delete entity')
    }
  },

  async createQuest(adventureId: string, data: QuestCreateData): Promise<any> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/quest`, {
      method: 'POST',
      headers: authHeaders(true),
      body: JSON.stringify(data),
    })
    if (!res.ok) {
      const payload = await res.json()
      throw new Error(payload.detail || 'Failed to create quest')
    }
    return await res.json()
  },

  async deleteQuest(adventureId: string, questId: string): Promise<void> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/quest/${encodeURIComponent(questId)}`, {
      method: 'DELETE',
      headers: authHeaders(false),
    })
    if (!res.ok) {
      const payload = await res.json()
      throw new Error(payload.detail || 'Failed to delete quest')
    }
  },

  async createAward(adventureId: string, data: AwardCreateData): Promise<any> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/award`, {
      method: 'POST',
      headers: authHeaders(true),
      body: JSON.stringify(data),
    })
    if (!res.ok) {
      const payload = await res.json()
      throw new Error(payload.detail || 'Failed to create award')
    }
    return await res.json()
  },

  async deleteAward(adventureId: string, awardKey: string): Promise<void> {
    const res = await fetch(`${API_BASE}/adventures/${adventureId}/editor/award/${encodeURIComponent(awardKey)}`, {
      method: 'DELETE',
      headers: authHeaders(false),
    })
    if (!res.ok) {
      const payload = await res.json()
      throw new Error(payload.detail || 'Failed to delete award')
    }
  },
}