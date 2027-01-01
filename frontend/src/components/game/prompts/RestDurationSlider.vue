<script setup lang="ts">
/** Duration slider of the rest dialogs: the chosen time, the hour it leads to, and the slider. */
import { computed, ref } from 'vue'
import { ArrowRight } from 'lucide-vue-next'
import { minuteOfDay, type GameTimeView } from '@/components/game/immersive/gameClockTime'
import { restEnd } from '@/utils/restTime'

const props = defineProps<{
  modelValue: number
  min: number
  max: number
  step: number
  /** The chosen time in words. */
  label: string
  sliderLabel: string
  /** The chosen time in minutes, for the hour it leads to (negative: back). */
  minutes: number
  gameTime: GameTimeView | null
  busy?: boolean
  /** Only the time is shown, there is nothing to slide. */
  fixed?: boolean
}>()

const emit = defineEmits<{ 'update:modelValue': [value: number]; confirm: [] }>()

const slider = ref<HTMLInputElement | null>(null)
defineExpose({ focus: () => slider.value?.focus({ preventScroll: true }) })

const minute = computed(() => minuteOfDay(props.gameTime))
const endTime = computed(() => {
  if (minute.value === null) return ''
  return restEnd(minute.value, props.minutes, /[AP]M/i.test(props.gameTime?.time || ''))
})
const endDay = computed(() => {
  const days = Math.floor(((minute.value ?? 0) + props.minutes) / (24 * 60))
  if (!days) return ''
  if (Math.abs(days) > 1) return days > 0 ? `${days} days later` : `${-days} days earlier`
  return days > 0 ? 'next day' : 'the day before'
})

const onInput = (event: Event): void => {
  emit('update:modelValue', Number((event.target as HTMLInputElement).value))
}
</script>

<template>
  <div>
    <div class="flex flex-wrap items-baseline justify-between gap-x-3 mb-1">
      <span class="rest-duration">{{ label }}</span>
      <span v-if="endTime" class="tw-prompt-hint flex items-center gap-1.5">
        {{ gameTime?.time }} <ArrowRight class="w-3 h-3" />
        <strong>{{ endTime }}</strong><template v-if="endDay"> ({{ endDay }})</template>
      </span>
    </div>
    <input
      v-if="!fixed"
      ref="slider"
      type="range"
      class="rest-slider"
      :aria-label="sliderLabel"
      :aria-valuetext="label"
      :min="min"
      :max="max"
      :step="step"
      :value="modelValue"
      :disabled="busy"
      @input="onInput"
      @keydown.enter.prevent="emit('confirm')"
    />
  </div>
</template>

<style scoped>
.rest-duration {
  color: var(--tw-narration-ink);
  font-family: var(--tw-font-label);
  font-size: 1.25rem;
  font-weight: 900;
}

.rest-slider {
  width: 100%;
  accent-color: var(--tw-accent);
  cursor: pointer;
}
</style>
