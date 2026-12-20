<script setup lang="ts">
/**
 * Special attacks of a character or NPC. In an adventure they save with their own button or
 * the entity form (the server checks the scripts); in draft mode (the "My characters" editor)
 * every change goes to the parent's draft as `update:attacks` and the sheet saves them.
 */
import { computed, ref, watch } from 'vue'
import { ChevronDown, ChevronRight, Lock, Plus, Save, Trash2 } from 'lucide-vue-next'
import type { SpecialAttack } from '@/types'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiSection from '@/components/ui/UiSection.vue'
import SpecialAttackForm, { type SpecialAttackDraft } from '@/components/editor/SpecialAttackForm.vue'
import { specialAttackService, type SpecialAttackOwner } from '@/services/specialAttackService'
import { useEntitySubform } from '@/components/editor/entity/entitySubforms'
import {
  AMOUNT_PATTERN,
  CATEGORY_META,
  checkLabel,
  costLabel,
  describeEffects,
  normalizeSpecialAttack,
} from '@/utils/specialAttacks'
import {
  EDITOR_ID_PREFIXES,
  MAX_EDITOR_ID_LENGTH,
  generateEditorId,
  isValidEditorId,
} from '@/utils/editor_utils'

const MAX_ATTACKS = 8
const LEGACY_SPECIAL_ID_PATTERN = /^[A-Z0-9_-]{1,128}$/
// Fields accepted by the backend schema (extra fields are rejected there).
const SCHEMA_KEYS: Array<keyof SpecialAttack> = [
  'id', 'name', 'description', 'action_type', 'category', 'cost_type', 'cost', 'mana_cost',
  'success_stat', 'difficulty', 'effects', 'target_scope', 'splash_radius', 'save_stat', 'spares_passive',
  'outcome_description', 'is_locked',
  'unlock_condition_type', 'unlock_condition_target', 'unlock_required_item_id',
  'unlock_required_scene_id', 'unlock_required_defeated_npc_id', 'unlock_guard_expression',
  'unlock_text', 'on_success_script', 'on_success_text', 'on_failure_script', 'on_failure_text',
]

const props = withDefaults(
  defineProps<{
    adventureId?: string
    targetType: SpecialAttackOwner
    targetId: string
    ownerName: string
    attacks: SpecialAttack[]
    referenceOptions?: Array<{ id: string; name?: string; type?: string }>
    /** No own save button: changes go to the parent's draft (`update:attacks`). */
    draftMode?: boolean
  }>(),
  { adventureId: '', referenceOptions: undefined, draftMode: false },
)

const emit = defineEmits<{
  saved: [attacks: SpecialAttack[]]
  'update:attacks': [attacks: SpecialAttack[]]
  /** Draft mode: the list has problems that block saving. */
  invalid: [invalid: boolean]
}>()

let keyCounter = 0
const drafts = ref<SpecialAttackDraft[]>([])
const expanded = ref<number | null>(null)
const saving = ref(false)
const error = ref('')
const savedNote = ref('')

const PRESETS: Record<string, Omit<SpecialAttack, 'id'>> = {
  Fireball: {
    name: 'Fireball', description: 'A roaring ball of flame.', action_type: 'ATTACK', category: 'MAGIC',
    cost_type: 'mana', cost: 25, effects: [{ target: 'target', stat: 'hp', amount: '-3d6' }],
    // Area settings only apply to the protagonist; NPCs keep a single-target fireball.
    target_scope: 'ALL_ENEMIES', save_stat: 'dexterity', difficulty: 13,
  },
  'Shield Bash': {
    name: 'Shield Bash', description: 'Slams the shield into the foe, leaving it dazed.', action_type: 'ATTACK',
    category: 'MELEE', cost_type: 'stamina', cost: 20,
    effects: [{ target: 'target', stat: 'hp', amount: '-1d6' }, { target: 'target', stat: 'dexterity', amount: '-2' }],
  },
  Insult: {
    name: 'Withering Insult', description: 'Words sharper than any blade.', action_type: 'UTILITY', category: 'SOCIAL',
    cost_type: 'stamina', cost: 10, success_stat: 'charisma',
    effects: [{ target: 'target', stat: 'charisma', amount: '-3' }, { target: 'target', stat: 'hp', amount: '-2' }],
  },
  'Battle Cry': {
    name: 'Battle Cry', description: 'A roar that steels the body.', action_type: 'UTILITY', category: 'OTHER',
    cost_type: 'stamina', cost: 15,
    effects: [{ target: 'self', stat: 'strength', amount: '+2' }, { target: 'self', stat: 'armor_class', amount: '+1' }],
  },
  Heal: {
    name: 'Mend Wounds', description: 'Soothing light closes wounds.', action_type: 'HEAL', category: 'MAGIC',
    cost_type: 'mana', cost: 15, effects: [{ target: 'self', stat: 'hp', amount: '+2d8' }],
  },
}

function toDraft(attack: SpecialAttack, originalId = ''): SpecialAttackDraft {
  const n = normalizeSpecialAttack(attack)
  return {
    ...attack,
    category: n.category,
    cost_type: n.cost_type,
    cost: n.cost,
    success_stat: n.success_stat,
    effects: n.effects.map((e) => ({ ...e })),
    // The form uses null for "single target" and "no saving throw".
    target_scope: n.target_scope === 'SINGLE' ? null : n.target_scope,
    splash_radius: n.splash_radius,
    save_stat: attack.save_stat ?? null,
    spares_passive: !!attack.spares_passive,
    on_success_script: attack.on_success_script ?? '',
    on_failure_script: attack.on_failure_script ?? '',
    _key: ++keyCounter,
    _originalId: originalId,
  }
}

// Keyed by content so parents may pass freshly built arrays without wiping unsaved edits.
// Last loaded attacks (serialized), to tell whether the list changed.
const loaded = ref('')

watch(() => `${props.targetId}:${JSON.stringify(props.attacks ?? [])}`, () => {
  // Draft mode: the parent echoes what this editor sent; keep the open drafts then.
  if (props.draftMode && JSON.stringify(props.attacks ?? []) === loaded.value) return
  drafts.value = (props.attacks ?? []).map((attack) => toDraft(attack, String(attack.id ?? '').trim().toUpperCase()))
  expanded.value = null
  loaded.value = serializedDrafts()
}, { immediate: true })

watch(drafts, () => {
  if (!props.draftMode) return
  const current = serializedDrafts()
  if (current === loaded.value) return
  loaded.value = current
  emit('update:attacks', JSON.parse(current) as SpecialAttack[])
}, { deep: true })

function addAttack(presetName?: string): void {
  if (drafts.value.length >= MAX_ATTACKS) return
  const preset = presetName ? PRESETS[presetName] : null
  const base: SpecialAttack = preset
    ? { ...preset, effects: preset.effects?.map((e) => ({ ...e })), id: '' }
    : { id: '', name: 'New Attack', action_type: 'ATTACK', category: 'MELEE', cost_type: 'stamina', cost: 10, effects: [{ target: 'target', stat: 'hp', amount: '-1d6' }] }
  base.id = generateEditorId({
    prefix: EDITOR_ID_PREFIXES.ATTACK,
    sourceName: base.name,
    takenIds: drafts.value.map((d) => d.id),
    maxLen: MAX_EDITOR_ID_LENGTH,
  })
  drafts.value.push(toDraft(base))
  expanded.value = drafts.value[drafts.value.length - 1]._key
}

function removeAttack(key: number): void {
  drafts.value = drafts.value.filter((d) => d._key !== key)
}

function isAllowedAttackId(draft: SpecialAttackDraft): boolean {
  const upperId = draft.id.trim().toUpperCase()
  if (isValidEditorId(upperId, MAX_EDITOR_ID_LENGTH)) return true
  return Boolean(draft._originalId) && upperId === draft._originalId && LEGACY_SPECIAL_ID_PATTERN.test(upperId)
}

const problems = computed(() => {
  const issues: string[] = []
  const ids = new Set<string>()
  for (const d of drafts.value) {
    const upperId = d.id.trim().toUpperCase()
    if (!d.name.trim()) issues.push('Every attack needs a name.')
    if (!isAllowedAttackId(d)) {
      issues.push(`"${d.name}": ID must use A-Z, 0-9, and _ only (max ${MAX_EDITOR_ID_LENGTH} chars).`)
    }
    if (ids.has(upperId)) issues.push(`Duplicate ID ${d.id}.`)
    ids.add(upperId)
    if (d.effects.some((e) => !AMOUNT_PATTERN.test(String(e.amount ?? '').replace(/\s/g, '')))) {
      issues.push(`"${d.name}": amounts must look like -2d6, +5 or -3.`)
    }
  }
  return issues
})

function serialize(d: SpecialAttackDraft): SpecialAttack {
  const out: Record<string, unknown> = {}
  for (const key of SCHEMA_KEYS) {
    const value = d[key]
    if (value !== undefined && value !== null && value !== '') out[key] = value
  }
  const cost = Math.max(0, Math.trunc(Number(d.cost) || 0))
  // Area settings only exist on protagonist area attacks; drop leftovers otherwise.
  const isArea = props.targetType === 'protagonist' && !!d.target_scope && d.target_scope !== 'SINGLE'
  if (!isArea) {
    for (const key of ['target_scope', 'splash_radius', 'save_stat', 'spares_passive'] as const) delete out[key]
  } else if (d.target_scope !== 'SPLASH') {
    delete out.splash_radius
  }
  return {
    ...(out as unknown as SpecialAttack),
    id: d.id.trim().toUpperCase(),
    name: d.name.trim(),
    description: d.description ?? '',
    cost,
    mana_cost: d.cost_type === 'mana' ? cost : 0,
    difficulty: d.difficulty ? Math.trunc(Number(d.difficulty)) : null,
    is_locked: props.targetType === 'protagonist' && !!d.is_locked,
    effects: d.effects.map((e) => ({ ...e, amount: String(e.amount ?? '').replace(/\s/g, '') })),
  }
}

function serializedDrafts(): string {
  return JSON.stringify(drafts.value.map(serialize))
}

watch(() => problems.value.length > 0, (invalid) => emit('invalid', invalid), { immediate: true })

async function persist(): Promise<SpecialAttack[]> {
  if (problems.value.length) throw new Error(problems.value[0])
  if (!props.adventureId) throw new Error('No adventure to save the attacks to.')
  const saved = await specialAttackService.save(props.adventureId, props.targetType, props.targetId, drafts.value.map(serialize))
  loaded.value = serializedDrafts()
  return saved
}

// Inside the entity form, "Save changes" saves the attacks; elsewhere the own button does.
const embedded = props.draftMode || useEntitySubform({
  label: 'Special attacks',
  isDirty: () => serializedDrafts() !== loaded.value,
  error: () => problems.value[0] ?? null,
  save: async () => {
    await persist()
  },
})

async function save(): Promise<void> {
  if (problems.value.length) return
  saving.value = true
  error.value = ''
  savedNote.value = ''
  try {
    const saved = await persist()
    savedNote.value = 'Saved.'
    emit('saved', saved)
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Failed to save.'
  } finally {
    saving.value = false
  }
}

function summary(d: SpecialAttackDraft): string {
  const n = normalizeSpecialAttack(d)
  return `${costLabel(n)} · ${checkLabel(n)} · ${describeEffects(d.effects) || 'no effects'}`
}
</script>

<template>
  <UiSection title="Special attacks" :description="`Abilities ${ownerName} can use besides the main attack.`">
    <template #actions>
      <div class="flex flex-wrap items-center gap-1.5">
        <span class="wb-hint mr-1">Add</span>
        <UiButton
          v-for="name in Object.keys(PRESETS)"
          :key="name"
          size="sm"
          :disabled="drafts.length >= MAX_ATTACKS"
          @click="addAttack(name)"
        >
          {{ name }}
        </UiButton>
        <UiButton size="sm" :icon="Plus" :disabled="drafts.length >= MAX_ATTACKS" @click="addAttack()">Blank</UiButton>
      </div>
    </template>

    <UiEmptyState v-if="!drafts.length" title="No special attacks yet" description="Add a preset or start from a blank attack." />

    <article v-for="(d, idx) in drafts" :key="d._key" class="rounded-xl border border-wb-line bg-wb-raised">
      <div class="flex items-center gap-2 px-3 py-2">
        <button
          type="button"
          class="flex min-w-0 flex-1 items-center gap-2 rounded-md text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
          :aria-expanded="expanded === d._key"
          @click="expanded = expanded === d._key ? null : d._key"
        >
          <component :is="expanded === d._key ? ChevronDown : ChevronRight" class="h-4 w-4 shrink-0 text-wb-muted" />
          <i :class="['ra text-base text-wb-muted', CATEGORY_META[normalizeSpecialAttack(d).category].icon]" aria-hidden="true" />
          <span class="wb-label truncate !text-wb-strong">{{ d.name || 'Unnamed' }}</span>
          <Lock v-if="targetType === 'protagonist' && d.is_locked" class="h-3.5 w-3.5 shrink-0 text-wb-warn" aria-label="Locked" />
          <span class="wb-mono truncate text-wb-muted">{{ summary(d) }}</span>
        </button>
        <UiIconButton :icon="Trash2" label="Remove attack" size="sm" variant="danger" @click="removeAttack(d._key)" />
      </div>
      <div v-if="expanded === d._key" class="border-t border-wb-line p-4">
        <SpecialAttackForm
          v-model="drafts[idx]"
          :is-protagonist="targetType === 'protagonist'"
          :reference-options="referenceOptions"
          :taken-ids="drafts.filter((o) => o._key !== d._key).map((o) => o.id)"
          :allow-lock="!draftMode"
        />
      </div>
    </article>

    <div class="flex flex-wrap items-center gap-3">
      <UiButton v-if="!embedded" :icon="Save" :loading="saving" :disabled="problems.length > 0" @click="save">Save special attacks</UiButton>
      <span v-if="savedNote" class="wb-hint !text-wb-accent-text" role="status">{{ savedNote }}</span>
      <span v-if="error" class="wb-hint !text-wb-danger-text" role="alert">{{ error }}</span>
      <span v-for="p in problems" :key="p" class="wb-hint !text-wb-warn-text">{{ p }}</span>
    </div>
  </UiSection>
</template>
