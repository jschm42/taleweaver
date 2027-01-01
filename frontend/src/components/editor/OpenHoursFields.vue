<script setup lang="ts">
/** Time spans and weekdays of a rule that holds at certain hours (exit opening hours, scene spawners). */
import { Plus, Trash2 } from 'lucide-vue-next'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import { WEEKDAYS, toggleDay, type Weekday } from './entity/npcRoutineTypes'
import { MAX_SPANS, emptySpan, type OpenSpan } from './exitAccessTypes'

withDefaults(defineProps<{ fromLabel?: string; toLabel?: string; noun?: string; newSpan?: () => OpenSpan }>(), {
  fromLabel: 'Opens',
  toLabel: 'Closes',
  noun: 'opening hours',
  newSpan: () => emptySpan(),
})
const spans = defineModel<OpenSpan[]>('spans', { required: true })
const days = defineModel<Weekday[]>('days', { required: true })

const DAY_LABELS: Record<Weekday, string> = { MON: 'Mon', TUE: 'Tue', WED: 'Wed', THU: 'Thu', FRI: 'Fri', SAT: 'Sat', SUN: 'Sun' }
</script>

<template>
  <div class="space-y-3">
    <div v-for="(span, index) in spans" :key="`span-${index}`" class="flex flex-wrap items-end gap-2">
      <UiField :label="fromLabel" class="w-[7.5rem] sm:w-32"><UiInput v-model="span.from" type="time" size="sm" /></UiField>
      <UiField :label="toLabel" class="w-[7.5rem] sm:w-32"><UiInput v-model="span.to" type="time" size="sm" /></UiField>
      <UiIconButton :icon="Trash2" :label="`Remove ${noun}`" variant="danger" @click="spans.splice(index, 1)" />
    </div>
    <UiButton size="sm" :icon="Plus" :disabled="spans.length >= MAX_SPANS" @click="spans.push(newSpan())">Add {{ noun }}</UiButton>

    <div v-if="spans.length" class="space-y-1">
      <p class="wb-label">Days</p>
      <div class="flex flex-wrap gap-1" role="group" aria-label="Days">
        <UiButton
          v-for="day in WEEKDAYS"
          :key="day"
          size="sm"
          :variant="days.includes(day) ? 'primary' : 'secondary'"
          :aria-pressed="days.includes(day)"
          @click="days = toggleDay(days, day)"
        >
          {{ DAY_LABELS[day] }}
        </UiButton>
      </div>
      <p class="wb-hint">None selected = every day. Weekdays need a start date in the time settings.</p>
    </div>
  </div>
</template>
