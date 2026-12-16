<script setup lang="ts">
import { computed, ref } from 'vue'
import { Plus, Trash2 } from 'lucide-vue-next'
import ScriptEditor from '@/components/editor/ScriptEditor.vue'
import TickDurationInput from '@/components/editor/status/TickDurationInput.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDisclosure from '@/components/ui/UiDisclosure.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'
import { useEditor } from '@/composables/editor/editorContext'
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import type { ConsumableApplyStatusDef, StatusEffectDef } from '@/types'

const ef = useEntityFormContext()
const editor = useEditor()
const consumeHooksOpen = ref(false)

const catalog = computed<StatusEffectDef[]>(() => {
  const raw = (editor.adventure as Record<string, any> | null)?.status_effects
  return Array.isArray(raw) ? raw : []
})

const effectOptions = computed(() =>
  catalog.value.map((e) => ({ value: e.id, label: `${e.name} (${e.id})` })),
)

const appliedRows = computed<ConsumableApplyStatusDef[]>(() =>
  Array.isArray(ef.localForm.apply_status_effects) ? ef.localForm.apply_status_effects : [],
)

function modeForEffect(effectId: string): 'time_ticks' | 'turns' {
  const def = catalog.value.find((e) => String(e.id || '').toUpperCase() === String(effectId || '').toUpperCase())
  return def?.tick_mode === 'turns' ? 'turns' : 'time_ticks'
}

function addAppliedRow(): void {
  const firstId = catalog.value[0]?.id || 'POISONED'
  const current = [...appliedRows.value]
  current.push({ effect_id: firstId, stacks: 1, chance: 1.0, duration_ticks: null, tick_interval_ticks: null })
  ef.localForm.apply_status_effects = current
}

function removeAppliedRow(idx: number): void {
  const current = [...appliedRows.value]
  current.splice(idx, 1)
  ef.localForm.apply_status_effects = current
}

function csvModel(field: 'cure_status_effects' | 'cure_categories' | 'cure_tags', upper: boolean) {
  return computed({
    get: () => (Array.isArray(ef.localForm[field]) ? ef.localForm[field].join(', ') : ''),
    set: (val: string) => {
      ef.localForm[field] = val
        .split(',')
        .map((s) => (upper ? s.trim().toUpperCase() : s.trim().toLowerCase()))
        .filter(Boolean)
    },
  })
}

const cureIdsText = csvModel('cure_status_effects', true)
const cureCategoriesText = csvModel('cure_categories', false)
const cureTagsText = csvModel('cure_tags', false)
</script>

<template>
  <div class="space-y-5 pt-4 border-t border-wb-line">
    <div class="flex items-center justify-between gap-2">
      <div>
        <p class="wb-subheading">Status triggers</p>
        <p class="wb-hint">Apply or cure status effects when this consumable is used.</p>
      </div>
      <UiButton variant="secondary" size="sm" :icon="Plus" @click="addAppliedRow">
        Add effect
      </UiButton>
    </div>

    <div v-if="appliedRows.length" class="space-y-3">
      <div
        v-for="(row, idx) in appliedRows"
        :key="idx"
        class="rounded-xl border border-wb-line bg-wb-surface p-3 space-y-3"
      >
        <div class="flex items-end gap-2">
          <UiField label="Status effect" class="flex-1">
            <UiSelect v-if="effectOptions.length" v-model="row.effect_id" :options="effectOptions" size="sm" />
            <UiInput v-else v-model="row.effect_id" placeholder="POISONED" />
          </UiField>
          <UiField label="Stacks" class="w-20">
            <UiInput v-model.number="row.stacks" type="number" min="1" max="99" />
          </UiField>
          <UiField label="Chance (0–1)" class="w-24">
            <UiInput v-model.number="row.chance" type="number" min="0" max="1" step="0.1" />
          </UiField>
          <UiIconButton :icon="Trash2" label="Remove effect trigger" size="sm" variant="danger" @click="removeAppliedRow(idx)" />
        </div>
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <UiField label="Duration override" hint="Leave empty to use the effect's default.">
            <TickDurationInput
              v-model="row.duration_ticks"
              :tick-mode="modeForEffect(row.effect_id)"
              :min="0"
              placeholder="Default"
              aria-label="Duration override"
            />
          </UiField>
          <UiField label="Repeat interval override" hint="Leave empty to use the effect's default.">
            <TickDurationInput
              v-model="row.tick_interval_ticks"
              :tick-mode="modeForEffect(row.effect_id)"
              :min="1"
              placeholder="Default"
              aria-label="Repeat interval override"
            />
          </UiField>
        </div>
      </div>
    </div>

    <div class="grid gap-3 sm:grid-cols-3">
      <UiField label="Cure status IDs" hint="Comma-separated IDs (e.g. POISONED).">
        <UiInput v-model="cureIdsText" placeholder="POISONED, SICK" />
      </UiField>
      <UiField label="Cure categories" hint="e.g. poison, disease, all">
        <UiInput v-model="cureCategoriesText" placeholder="poison, ailment" />
      </UiField>
      <UiField label="Cure tags" hint="Matched against status cure_tags.">
        <UiInput v-model="cureTagsText" placeholder="antidote, herbal" />
      </UiField>
    </div>

    <UiDisclosure v-model:open="consumeHooksOpen" label="Consume script & text" hint="on_consume_text and on_consume_script">
      <div class="space-y-4">
        <UiField label="Consume message (on_consume_text)" hint="Optional fixed message shown when consumed.">
          <UiTextarea v-model="ef.localForm.on_consume_text" :rows="2" placeholder="The bitter tonic settles your stomach." />
        </UiField>
        <UiField label="on_consume_script" hint="Executed with `item` in scope after status updates.">
          <ScriptEditor v-model="ef.localForm.on_consume_script" min-height="80px" />
        </UiField>
      </div>
    </UiDisclosure>
  </div>
</template>
