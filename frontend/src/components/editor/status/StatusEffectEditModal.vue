<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check } from 'lucide-vue-next'
import EditorIdInput from '@/components/editor/EditorIdInput.vue'
import ScriptEditor from '@/components/editor/ScriptEditor.vue'
import TickDurationInput from '@/components/editor/status/TickDurationInput.vue'
import { useEditor } from '@/composables/editor/editorContext'
import { STACKING_MODES, STATUS_CATEGORIES, TICK_MODES } from '@/composables/editor/useStatusEffects'
import type { StatusEffectDef } from '@/types'
import { MAX_EDITOR_ID_LENGTH } from '@/utils/editor_utils'
import { describeEffectSchedule, getAdventureClockContext } from '@/utils/tickDuration'
import UiButton from '@/components/ui/UiButton.vue'
import UiDisclosure from '@/components/ui/UiDisclosure.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'

const open = defineModel<boolean>('open', { required: true })
const effect = defineModel<StatusEffectDef>('effect', { required: true })

defineProps<{
  isNew: boolean
  saving: boolean
  takenIds: string[]
}>()

const emit = defineEmits<{ save: [] }>()
const editor = useEditor()
const scriptsOpen = ref(false)
const clockCtx = computed(() =>
  getAdventureClockContext((editor.form?.time_system ? editor.form : editor.adventure) as any),
)
const scheduleSummary = computed(() =>
  describeEffectSchedule(
    {
      durationTicks: effect.value.duration_ticks,
      intervalTicks: effect.value.tick_interval_ticks,
      maxTicks: effect.value.max_ticks,
      tickMode: effect.value.tick_mode,
    },
    clockCtx.value,
  ),
)

const CATEGORY_OPTIONS = STATUS_CATEGORIES.map((c) => ({ value: c, label: c.charAt(0).toUpperCase() + c.slice(1) }))
const TICK_MODE_OPTIONS = TICK_MODES.map((m) => ({
  value: m,
  label: m === 'time_ticks' ? 'In-game clock (passes with time)' : 'Per turn (scene/chapter change)',
}))
const STACKING_OPTIONS = STACKING_MODES.map((s) => ({
  value: s,
  label: s.charAt(0).toUpperCase() + s.slice(1),
}))

const cureTagsText = computed({
  get: () => (effect.value.cure_tags || []).join(', '),
  set: (val: string) => {
    effect.value.cure_tags = val
      .split(',')
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean)
  },
})

function numModel(field: 'max_ticks') {
  return computed({
    get: () => (effect.value[field] != null ? String(effect.value[field]) : ''),
    set: (val: string) => {
      const trimmed = val.trim()
      effect.value[field] = trimmed === '' ? null : Number(trimmed)
    },
  })
}

const maxTicksInput = numModel('max_ticks')

function tickDeltaModel(key: 'hp' | 'stamina' | 'mana') {
  return computed({
    get: () => {
      const val = effect.value.tick_effects?.[key]
      return val !== undefined && val !== null ? String(val) : ''
    },
    set: (raw: string) => {
      const trimmed = raw.trim()
      const next = { ...(effect.value.tick_effects || {}) }
      if (!trimmed) {
        delete next[key]
      } else {
        const asNum = Number(trimmed)
        next[key] = !Number.isNaN(asNum) && /^-?\d+$/.test(trimmed) ? asNum : trimmed
      }
      effect.value.tick_effects = Object.keys(next).length ? next : null
    },
  })
}

const tickHp = tickDeltaModel('hp')
const tickStamina = tickDeltaModel('stamina')
const tickMana = tickDeltaModel('mana')

function statModModel(stat: 'strength' | 'dexterity' | 'intelligence' | 'armor_class') {
  return computed({
    get: () => {
      const val = effect.value.stat_modifiers?.[stat]
      return val !== undefined && val !== null ? String(val) : ''
    },
    set: (raw: string) => {
      const trimmed = raw.trim()
      const next = { ...(effect.value.stat_modifiers || {}) }
      if (!trimmed) delete next[stat]
      else next[stat] = Number(trimmed) || 0
      effect.value.stat_modifiers = Object.keys(next).length ? next : null
    },
  })
}

const modStrength = statModModel('strength')
const modDexterity = statModModel('dexterity')
const modIntelligence = statModModel('intelligence')
const modArmorClass = statModModel('armor_class')

const canSave = computed(() => Boolean(String(effect.value.name || '').trim() && String(effect.value.id || '').trim()))
</script>

<template>
  <UiModal
    v-model:open="open"
    :title="isNew ? 'New status effect' : `Edit status effect: ${effect.name || effect.id}`"
    description="Declarative buff, ailment, poison or need applied by consumables or scripts."
    size="xl"
    :persistent="saving"
  >
    <div class="space-y-5">
      <div class="grid gap-4 sm:grid-cols-2">
        <UiField label="Display name" required>
          <UiInput v-model="effect.name" placeholder="e.g. Poisoned" />
        </UiField>
        <UiField label="Category">
          <UiSelect v-model="effect.category" :options="CATEGORY_OPTIONS" />
        </UiField>
      </div>

      <UiField label="Status ID" required :hint="isNew ? 'UPPER_SNAKE_CASE identifier used in scripts and consumables.' : 'Cannot change after creation.'">
        <EditorIdInput
          v-model="effect.id"
          prefix="STATUS_"
          :source-name="effect.name"
          :taken-ids="takenIds"
          :original-id="isNew ? null : effect.id"
          :disabled="!isNew"
          :max-length="MAX_EDITOR_ID_LENGTH"
        />
      </UiField>

      <UiField label="Description">
        <UiTextarea v-model="effect.description" :rows="2" placeholder="What the player sees in the status panel." />
      </UiField>

      <div class="grid gap-4 sm:grid-cols-2">
        <UiField label="Progresses with" hint="Clock = passes with time & travel; Turn = scene changes.">
          <UiSelect v-model="effect.tick_mode" :options="TICK_MODE_OPTIONS" />
        </UiField>
        <UiField label="Re-apply behavior" hint="What happens when applied while already active.">
          <UiSelect v-model="effect.stacking" :options="STACKING_OPTIONS" />
        </UiField>
      </div>

      <UiNotice
        v-if="!clockCtx.clockEnabled && effect.tick_mode !== 'turns'"
        tone="warn"
        title="In-game clock is turned off"
      >
        Enable the clock in Time &amp; pacing, or switch &ldquo;Progresses with&rdquo; to Per turn so this effect can advance.
      </UiNotice>

      <div class="grid gap-4 sm:grid-cols-2">
        <UiField label="Duration" hint="How long it lasts. Empty = until cured.">
          <TickDurationInput
            v-model="effect.duration_ticks"
            :tick-mode="effect.tick_mode"
            :min="0"
            placeholder="Until cured"
            aria-label="Duration"
          />
        </UiField>
        <UiField label="Repeats every" hint="How often health/stamina/mana changes fire. Empty = passive.">
          <TickDurationInput
            v-model="effect.tick_interval_ticks"
            :tick-mode="effect.tick_mode"
            :min="1"
            placeholder="Passive"
            aria-label="Repeat interval"
          />
        </UiField>
      </div>

      <div class="grid gap-4 sm:grid-cols-2">
        <UiField label="Max stacks">
          <UiInput v-model.number="effect.max_stacks" type="number" min="1" max="99" />
        </UiField>
        <UiField label="Max repeats" hint="Optional limit on total repeats before expiring.">
          <UiInput v-model="maxTicksInput" type="number" min="1" placeholder="Unlimited" />
        </UiField>
      </div>

      <UiNotice tone="info" title="Schedule preview">
        {{ scheduleSummary }}
      </UiNotice>

      <div class="grid gap-4 sm:grid-cols-3">
        <UiField label="HP per repeat" hint="Integer or dice formula (e.g. -5 or -1d4).">
          <UiInput v-model="tickHp" placeholder="e.g. -5 or -1d4" />
        </UiField>
        <UiField label="Stamina per repeat">
          <UiInput v-model="tickStamina" placeholder="e.g. -2" />
        </UiField>
        <UiField label="Mana per repeat">
          <UiInput v-model="tickMana" placeholder="e.g. +3" />
        </UiField>
      </div>

      <div class="grid gap-4 sm:grid-cols-4">
        <UiField label="STR mod">
          <UiInput v-model="modStrength" type="number" placeholder="0" />
        </UiField>
        <UiField label="DEX mod">
          <UiInput v-model="modDexterity" type="number" placeholder="0" />
        </UiField>
        <UiField label="INT mod">
          <UiInput v-model="modIntelligence" type="number" placeholder="0" />
        </UiField>
        <UiField label="AC mod">
          <UiInput v-model="modArmorClass" type="number" placeholder="0" />
        </UiField>
      </div>

      <UiField label="Cure tags" hint="Comma-separated tags matched by consumables with cure_tags (e.g. antidote, medicine).">
        <UiInput v-model="cureTagsText" placeholder="antidote, herbal" />
      </UiField>

      <UiField label="GM narration hint" hint="Short cue passed into Pass 1/Pass 2 while active.">
        <UiInput v-model="effect.gm_narration_hint" placeholder="e.g. Pale skin, trembling hands." />
      </UiField>

      <UiDisclosure v-model:open="scriptsOpen" label="Scripts & lifecycle hooks" hint="on_apply, on_tick, on_expire, on_cure">
        <div class="space-y-4">
          <UiField label="on_apply_script">
            <ScriptEditor v-model="effect.on_apply_script" min-height="72px" />
          </UiField>
          <UiField label="on_tick_script">
            <ScriptEditor v-model="effect.on_tick_script" min-height="72px" />
          </UiField>
          <UiField label="on_expire_script">
            <ScriptEditor v-model="effect.on_expire_script" min-height="72px" />
          </UiField>
          <UiField label="on_cure_script">
            <ScriptEditor v-model="effect.on_cure_script" min-height="72px" />
          </UiField>
        </div>
      </UiDisclosure>
    </div>

    <template #footer>
      <UiButton variant="ghost" :disabled="saving" @click="open = false">Cancel</UiButton>
      <UiButton variant="primary" :icon="Check" :loading="saving" :disabled="!canSave" @click="emit('save')">
        Save status effect
      </UiButton>
    </template>
  </UiModal>
</template>
