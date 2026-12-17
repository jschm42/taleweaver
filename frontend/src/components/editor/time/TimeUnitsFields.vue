<script setup lang="ts">
import { computed, ref } from 'vue'
import UiDisclosure from '@/components/ui/UiDisclosure.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSection from '@/components/ui/UiSection.vue'
import { useTimeSettings } from '@/composables/editor/useTimeSettings'

/** Custom time units system: unit name, start value, units per turn, GM limit and sub-steps. */
const time = useTimeSettings()
const { form, errors } = time
const advancedOpen = ref(false)

const unit = computed(() => String(form.time_config?.unit_name || '').trim() || 'units')

const toNumber = (value: string | number | null): number | null => (value === null || value === '' ? null : Number(value))
</script>

<template>
  <div class="space-y-8">
    <UiSection title="Start" description="The counter the adventure starts with.">
      <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
        <UiField label="Unit name" hint="e.g. Lightyears, Blobs, Cycles." :error="errors.unit_name">
          <UiInput
            :model-value="form.time_config?.unit_name ?? 'Blobs'"
            maxlength="30"
            placeholder="e.g. Lightyears"
            @update:model-value="time.setConfig('unit_name', $event ?? '')"
          />
        </UiField>
        <UiField label="Start value" hint="Counter value at the start (0–10,000)." :error="errors.initial_value">
          <UiInput
            type="number"
            min="0"
            max="10000"
            step="any"
            :model-value="form.time_config?.initial_value ?? 0"
            @update:model-value="time.setConfig('initial_value', toNumber($event) ?? 0)"
          />
        </UiField>
      </div>
    </UiSection>

    <UiSection title="Pacing" description="How fast the counter grows." class="border-t border-wb-line pt-6">
      <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
        <UiField
          :label="`${unit} per turn`"
          hint="Advances after each narrated message and drives status effects & timers."
          info="How many units pass per narrated player message (1–10,000). Status effects and timers run on this same timeline. Scripts can adjust pacing live with tw.time.set_ticks_per_turn()."
          :error="errors.units_pacing"
        >
          <UiInput
            type="number"
            min="0.001"
            max="10000"
            step="any"
            :model-value="form.time_per_turn ?? 1"
            @update:model-value="form.time_per_turn = toNumber($event)"
          />
        </UiField>
        <UiField
          :label="`Max ${unit} per turn (GM limit)`"
          hint="Caps the time per turn plus the GM's extra time. Empty: no cap."
          :error="errors.units_max"
        >
          <UiInput
            type="number"
            min="0.001"
            max="10000"
            step="any"
            placeholder="No cap"
            :model-value="form.max_time_per_turn ?? null"
            @update:model-value="form.max_time_per_turn = toNumber($event)"
          />
        </UiField>
      </div>
    </UiSection>

    <UiDisclosure
      v-model:open="advancedOpen"
      label="Sub-steps & finer status timing"
      hint="Optional: split 1 unit into smaller steps"
    >
      <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
        <UiField
          :label="`Steps per ${unit}`"
          hint="Default 1. Increase (e.g. 10) if status effects should trigger faster than once per whole unit."
          info="Internally, all timers and status effects count in engine steps (ticks). At 1, each step is one full unit; at 10, 5 steps equal half a unit."
        >
          <UiInput
            type="number"
            min="1"
            max="1000"
            step="1"
            :model-value="form.time_config?.ticks_per_unit ?? 1"
            @update:model-value="time.setConfig('ticks_per_unit', Math.max(1, Number(toNumber($event) ?? 1)))"
          />
        </UiField>
        <UiField
          label="Sub-step label"
          hint="Optional name for one sub-step (shown in status effect forms, e.g. Hours or Beats)."
        >
          <UiInput
            :model-value="form.time_config?.sub_unit_name ?? ''"
            maxlength="30"
            placeholder="e.g. Hours, Segments, Beats"
            @update:model-value="time.setConfig('sub_unit_name', String($event ?? '').trim())"
          />
        </UiField>
      </div>
    </UiDisclosure>
  </div>
</template>
