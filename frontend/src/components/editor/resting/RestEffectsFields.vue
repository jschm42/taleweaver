<script setup lang="ts">
/** What a rest restores and which status effects it sets or cures (adventure and item). */
import { computed } from 'vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiMultiCombobox from '@/components/ui/UiMultiCombobox.vue'
import { useEditor } from '@/composables/editor/editorContext'
import { isLength, type RestEffects } from '@/utils/restSettings'

const model = defineModel<RestEffects>({ required: true })
defineProps<{ isUnits: boolean }>()

const editor = useEditor()

const RECOVERY = [
  { key: 'hp_per_hour', label: 'HP' },
  { key: 'stamina_per_hour', label: 'Stamina' },
  { key: 'mana_per_hour', label: 'Mana' },
] as const

const catalog = computed<string[]>(() => {
  const raw = (editor.adventure as Record<string, any> | null)?.status_effects
  return Array.isArray(raw) ? raw.map((effect) => String(effect.id)) : []
})

const durationError = computed(() => {
  const value = model.value.min_duration
  return value.trim() && !isLength(value) ? 'A duration such as 30m, 6h or 1h 30m.' : undefined
})

function set<K extends keyof RestEffects>(key: K, value: RestEffects[K]): void {
  model.value = { ...model.value, [key]: value }
}

function setShare(key: (typeof RECOVERY)[number]['key'], raw: string | number | null): void {
  set(key, Math.max(0, Math.min(100, Math.round(Number(raw) || 0))))
}
</script>

<template>
  <div class="space-y-4">
    <div>
      <div class="grid grid-cols-3 gap-4">
        <UiField v-for="entry in RECOVERY" :key="entry.key" :label="`${entry.label} (%)`">
          <UiInput
            type="number"
            min="0"
            max="100"
            :model-value="model[entry.key]"
            @update:model-value="(value) => setShare(entry.key, value)"
          />
        </UiField>
      </div>
      <p class="wb-hint mt-2">
        Share of the maximum restored per {{ isUnits ? 'time unit' : 'hour' }} of rest; 0 restores nothing. An
        interrupted rest counts up to the interruption. Turning time back never restores anything.
      </p>
    </div>

    <p v-if="!catalog.length" class="wb-hint">
      To let a rest set or cure status effects, create them on the Status effects page first.
    </p>
    <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-2">
      <UiField label="Sets status effects" hint="After a rest nothing interrupted.">
        <UiMultiCombobox
          :model-value="model.apply_status_effects"
          :options="catalog"
          :allow-custom="false"
          placeholder="None"
          @update:model-value="(value: string[]) => set('apply_status_effects', value)"
        />
      </UiField>
      <UiField label="Cures status effects" hint="After a rest nothing interrupted.">
        <UiMultiCombobox
          :model-value="model.cure_status_effects"
          :options="catalog"
          :allow-custom="false"
          placeholder="None"
          @update:model-value="(value: string[]) => set('cure_status_effects', value)"
        />
      </UiField>
      <UiField
        label="Status effects need at least"
        hint="A shorter rest changes no status effect; empty: every rest counts."
        :error="durationError"
      >
        <UiInput
          :model-value="model.min_duration"
          :placeholder="isUnits ? 'e.g. 4' : 'e.g. 6h'"
          @update:model-value="(value) => set('min_duration', String(value ?? ''))"
        />
      </UiField>
    </div>
  </div>
</template>
