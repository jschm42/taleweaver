<script setup lang="ts">
/** WeekdayPicker — toggles for the weekdays a time window applies to; none = every day. */
import UiButton from '@/components/ui/UiButton.vue'
import { WEEKDAYS, toggleDay, type Weekday } from './entity/npcRoutineTypes'

const days = defineModel<Weekday[]>({ default: () => [] })

const dayLabel = (day: Weekday): string => day.charAt(0) + day.slice(1).toLowerCase()
</script>

<template>
  <div class="space-y-1">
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
        {{ dayLabel(day) }}
      </UiButton>
    </div>
    <p class="wb-hint">None selected = every day. Weekdays need a start date in the time settings.</p>
  </div>
</template>
