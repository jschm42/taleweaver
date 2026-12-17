import { computed, type ComputedRef } from 'vue'
import type { EditorContext } from '@/composables/editor/editorContext'
import { adventureService } from '@/services/adventureService'
import type { StatusEffectDef } from '@/types'
import { MAX_EDITOR_ID_LENGTH, generateEditorId, isValidEditorId } from '@/utils/editor_utils'

export const STATUS_CATEGORIES = [
  'poison',
  'disease',
  'ailment',
  'need',
  'buff',
  'debuff',
  'curse',
] as const

export const TICK_MODES = ['time_ticks', 'turns'] as const
export const STACKING_MODES = ['refresh', 'stack', 'ignore'] as const

export interface StatusEffectsManager {
  effects: ComputedRef<StatusEffectDef[]>
  blankEffect: () => StatusEffectDef
  editableCopy: (effect: StatusEffectDef) => StatusEffectDef
  save: (effect: StatusEffectDef, isNew: boolean) => Promise<boolean>
  remove: (effectId: string) => Promise<void>
}

function normalizeList(raw: unknown): StatusEffectDef[] {
  return Array.isArray(raw) ? raw.filter((e): e is StatusEffectDef => Boolean(e && typeof e === 'object')) : []
}

export function useStatusEffects(editor: EditorContext): StatusEffectsManager {
  const effects = computed(() => normalizeList((editor.adventure as Record<string, any> | null)?.status_effects))

  function editableCopy(effect: StatusEffectDef): StatusEffectDef {
    return {
      id: effect.id || '',
      name: effect.name || '',
      description: effect.description || '',
      category: effect.category || 'debuff',
      icon: effect.icon || '',
      color: effect.color || '',
      duration_ticks: effect.duration_ticks ?? null,
      tick_interval_ticks: effect.tick_interval_ticks ?? null,
      max_ticks: effect.max_ticks ?? null,
      tick_mode: effect.tick_mode || 'time_ticks',
      stacking: effect.stacking || 'refresh',
      max_stacks: effect.max_stacks ?? 1,
      on_apply_effects: effect.on_apply_effects ? { ...effect.on_apply_effects } : null,
      tick_effects: effect.tick_effects ? { ...effect.tick_effects } : null,
      stat_modifiers: effect.stat_modifiers ? { ...effect.stat_modifiers } : null,
      cure_tags: Array.isArray(effect.cure_tags) ? [...effect.cure_tags] : [],
      gm_narration_hint: effect.gm_narration_hint || '',
      on_apply_script: effect.on_apply_script || '',
      on_tick_script: effect.on_tick_script || '',
      on_expire_script: effect.on_expire_script || '',
      on_cure_script: effect.on_cure_script || '',
    }
  }

  function blankEffect(): StatusEffectDef {
    return editableCopy({
      id: generateEditorId({
        prefix: 'STATUS_',
        takenIds: effects.value.map((e) => String(e.id || '')),
        maxLen: MAX_EDITOR_ID_LENGTH,
      }),
      name: '',
      category: 'poison',
      duration_ticks: 30,
      tick_interval_ticks: 5,
      tick_mode: 'time_ticks',
      stacking: 'refresh',
      max_stacks: 1,
      tick_effects: { hp: -5 },
    })
  }

  function validate(effect: StatusEffectDef, isNew: boolean): string | null {
    if (!String(effect.name || '').trim()) {
      return 'The status effect needs a display name.'
    }
    const id = String(effect.id || '').trim().toUpperCase()
    if (isNew && !isValidEditorId(id, MAX_EDITOR_ID_LENGTH)) {
      return `The ID may use A-Z, 0-9 and _ only (up to ${MAX_EDITOR_ID_LENGTH} characters).`
    }
    if (isNew && effects.value.some((e) => String(e.id || '').toUpperCase() === id)) {
      return `A status effect with ID "${id}" already exists.`
    }
    if (effect.tick_interval_ticks != null && effect.tick_interval_ticks <= 0) {
      return 'Tick interval must be greater than 0.'
    }
    if (effect.duration_ticks != null && effect.duration_ticks < 0) {
      return 'Duration ticks cannot be negative.'
    }
    if (effect.max_ticks != null && effect.max_ticks <= 0) {
      return 'Max ticks must be greater than 0.'
    }
    if ((effect.max_stacks ?? 1) < 1) {
      return 'Max stacks must be at least 1.'
    }
    return null
  }

  async function persist(list: StatusEffectDef[], okMessage: string): Promise<boolean> {
    if (!editor.adventure?.id) return false
    editor.isSaving = true
    try {
      await adventureService.updateAdventure(editor.adventure.id, { status_effects: list })
      await editor.fetchAdventure()
      editor.addNotification(okMessage, 'success')
      return true
    } catch (error: unknown) {
      editor.addNotification(error instanceof Error ? error.message : 'Failed to update status effects.', 'error')
      return false
    } finally {
      editor.isSaving = false
    }
  }

  async function save(effect: StatusEffectDef, isNew: boolean): Promise<boolean> {
    const problem = validate(effect, isNew)
    if (problem) {
      editor.addNotification(problem, 'error')
      return false
    }
    const cleanId = String(effect.id).trim().toUpperCase()
    const entry = { ...editableCopy(effect), id: cleanId }
    const list = [...effects.value]
    if (isNew) {
      list.push(entry)
    } else {
      const idx = list.findIndex((e) => String(e.id).toUpperCase() === cleanId)
      if (idx >= 0) list[idx] = entry
      else list.push(entry)
    }
    return persist(list, 'Status effect saved.')
  }

  async function remove(effectId: string): Promise<void> {
    const target = String(effectId || '').toUpperCase()
    const next = effects.value.filter((e) => String(e.id || '').toUpperCase() !== target)
    await persist(next, 'Status effect deleted.')
  }

  return { effects, blankEffect, editableCopy, save, remove }
}
