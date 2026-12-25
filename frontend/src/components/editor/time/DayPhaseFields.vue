<script setup lang="ts">
/** When dawn, day, dusk and night begin (`time_config.day_phases`; backend: rules/day_phase.py). */
import { computed } from 'vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSection from '@/components/ui/UiSection.vue'
import { useTimeSettings } from '@/composables/editor/useTimeSettings'
import { DAY_PHASE_LABELS, DAY_PHASES, DEFAULT_PHASE_STARTS, type DayPhase } from '@/utils/dayPhases'

const time = useTimeSettings()
const { form, errors } = time

const starts = computed(() => ({ ...DEFAULT_PHASE_STARTS, ...(form.time_config?.day_phases || {}) }))

function setStart(phase: DayPhase, value: string | number | null): void {
  time.setConfig('day_phases', { ...starts.value, [phase]: value || DEFAULT_PHASE_STARTS[phase] })
}
</script>

<template>
  <UiSection
    title="Times of day"
    description="When each part of the day begins. Used by the clock, the Game Master and the scene images for dawn, dusk and night."
    class="border-t border-wb-line pt-6"
  >
    <div class="grid grid-cols-2 gap-4 md:grid-cols-4">
      <UiField v-for="phase in DAY_PHASES" :key="phase" :label="DAY_PHASE_LABELS[phase]">
        <UiInput type="time" :model-value="starts[phase]" @update:model-value="setStart(phase, $event)" />
      </UiField>
    </div>
    <p v-if="errors.day_phases" class="wb-hint !text-wb-danger-text" role="alert">{{ errors.day_phases }}</p>
    <UiButton v-if="form.time_config?.day_phases" size="sm" variant="ghost" @click="time.setConfig('day_phases', null)">
      Reset to default times
    </UiButton>
  </UiSection>
</template>
