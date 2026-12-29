<script setup lang="ts">
/**
 * Rest dialog, shown inline at the end of the story feed: the player picks how long the hero
 * rests or waits, sees when that ends, and confirms. The clock then jumps forward.
 */
import { computed, ref, watch } from 'vue'
import { ArrowRight, MoonStar } from 'lucide-vue-next'
import InlinePromptPanel from './InlinePromptPanel.vue'
import { minuteOfDay, type GameTimeView } from '@/components/game/immersive/gameClockTime'
import type { DayPhase } from '@/utils/dayPhases'
import { restCommand, restEnd, restLabel, restPresets, restScale, type RestPreset } from '@/utils/restTime'

const props = defineProps<{
  open: boolean
  gameTime: GameTimeView | null
  dayPhases?: Partial<Record<DayPhase, string>> | null
  busy?: boolean
}>()

const emit = defineEmits<{
  close: []
  rest: [command: string]
}>()

const DEFAULT_PRESET = 2
const isUnits = computed(() => Boolean(props.gameTime?.isUnits))
const minute = computed(() => minuteOfDay(props.gameTime))
const unitName = computed(() => props.gameTime?.unitName || 'units')
const scale = computed(() => restScale(isUnits.value))
const presets = computed(() =>
  restPresets({ isUnits: isUnits.value, minute: minute.value, dayPhases: props.dayPhases }, unitName.value))

const amount = ref(0)
/** The chosen preset; moving the slider drops it. */
const presetId = ref<string | null>(null)
const sliderRef = ref<HTMLInputElement | null>(null)

const choosePreset = (preset: RestPreset): void => {
  amount.value = preset.amount
  presetId.value = preset.id
}

const onSlide = (event: Event): void => {
  amount.value = Number((event.target as HTMLInputElement).value)
  presetId.value = null
}

watch(() => props.open, (isOpen) => {
  if (isOpen) choosePreset(presets.value[DEFAULT_PRESET])
}, { immediate: true })

const duration = computed(() => restLabel(amount.value, isUnits.value, unitName.value))
const endTime = computed(() => {
  if (minute.value === null) return ''
  return restEnd(minute.value, amount.value, /[AP]M/i.test(props.gameTime?.time || ''))
})
const endsNextDay = computed(() => minute.value !== null && minute.value + amount.value >= 24 * 60)

const confirm = (): void => {
  if (props.busy) return
  const until = presets.value.find((preset) => preset.id === presetId.value)?.until
  emit('rest', restCommand(amount.value, isUnits.value, until))
}
</script>

<template>
  <InlinePromptPanel
    :open="open"
    label="Rest"
    title="How long do you want to rest?"
    :busy="busy"
    @close="emit('close')"
    @revealed="sliderRef?.focus({ preventScroll: true })"
  >
    <template #label-icon><MoonStar class="w-3 h-3" /></template>

    <form class="space-y-4" @submit.prevent="confirm">
      <div class="flex flex-wrap gap-2">
        <button
          v-for="preset in presets"
          :key="preset.id"
          type="button"
          class="tw-prompt-action tw-prompt-action--ghost rest-preset"
          :class="{ 'is-active': presetId === preset.id }"
          :aria-pressed="presetId === preset.id"
          :disabled="busy"
          @click="choosePreset(preset)"
        >{{ preset.label }}</button>
      </div>

      <div>
        <div class="flex items-baseline justify-between gap-3 mb-1">
          <span class="rest-duration">{{ duration }}</span>
          <span v-if="endTime" class="tw-prompt-hint flex items-center gap-1.5">
            {{ gameTime?.time }} <ArrowRight class="w-3 h-3" />
            <strong>{{ endTime }}</strong><template v-if="endsNextDay"> (next day)</template>
          </span>
        </div>
        <input
          ref="sliderRef"
          type="range"
          class="rest-slider"
          aria-label="How long to rest"
          :aria-valuetext="duration"
          :min="scale.min"
          :max="scale.max"
          :step="scale.step"
          :value="amount"
          :disabled="busy"
          @input="onSlide"
          @keydown.enter.prevent="confirm"
        />
      </div>

      <div class="flex flex-wrap items-center justify-between gap-3">
        <p class="tw-prompt-hint">The world goes on meanwhile. Something may interrupt you.</p>
        <button type="submit" class="tw-prompt-action ml-auto" :disabled="busy">
          <MoonStar class="w-4 h-4" /> Rest
        </button>
      </div>
    </form>
  </InlinePromptPanel>
</template>

<style scoped>
.rest-preset {
  padding: 0.45rem 0.8rem;
}

.rest-preset.is-active {
  border-color: var(--tw-accent);
  background: color-mix(in srgb, var(--tw-accent) 22%, transparent);
}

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
