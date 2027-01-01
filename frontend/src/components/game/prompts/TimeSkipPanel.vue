<script setup lang="ts">
/**
 * Dialog of an item that lets time pass or turns it back (a bed, a campfire, an hourglass): its
 * ready-made choices and, if the author allows it, a slider for any time in a range.
 */
import { computed, ref, watch } from 'vue'
import { History, Hourglass } from 'lucide-vue-next'
import InlinePromptPanel from './InlinePromptPanel.vue'
import RestDurationSlider from './RestDurationSlider.vue'
import type { GameTimeView } from '@/components/game/immersive/gameClockTime'
import { startTicks, timeSkipCommand, timeSkipLabel, timeSkipOf, type TimeSkipOption } from '@/utils/timeSkip'

const props = defineProps<{
  open: boolean
  item: any
  gameTime: GameTimeView | null
  busy?: boolean
}>()

const emit = defineEmits<{ close: []; skip: [command: string] }>()

const view = computed(() => timeSkipOf(props.item))
const free = computed(() => view.value?.free ?? null)
/** The chosen option; moving the slider drops it. */
const option = ref<TimeSkipOption | null>(null)
const ticks = ref(0)
const sliderRef = ref<InstanceType<typeof RestDurationSlider> | null>(null)

const chooseOption = (chosen: TimeSkipOption): void => {
  option.value = chosen
  ticks.value = chosen.ticks
}

const onSlide = (value: number): void => {
  option.value = null
  ticks.value = value
}

watch(() => props.open, (isOpen) => {
  if (!isOpen || !view.value) return
  const [first] = view.value.options
  if (first) chooseOption(first)
  else if (free.value) onSlide(startTicks(free.value, view.value.unit_ticks))
}, { immediate: true })

const goesBack = computed(() => ticks.value < 0)
const label = computed(() => timeSkipLabel(
  ticks.value,
  view.value?.unit_ticks || 1,
  Boolean(props.gameTime?.isUnits),
  props.gameTime?.unitName,
))
const hint = computed(() => (goesBack.value
  ? 'Only the clock turns back. What you did, carry and know stays.'
  : 'The world goes on meanwhile. Something may interrupt you.'))

const confirm = (): void => {
  if (props.busy || !ticks.value) return
  emit('skip', timeSkipCommand(props.item, option.value ?? ticks.value))
}
</script>

<template>
  <InlinePromptPanel
    :open="open && Boolean(view)"
    label="Time"
    :title="item?.name || 'Time'"
    :busy="busy"
    @close="emit('close')"
    @revealed="sliderRef?.focus()"
  >
    <template #label-icon><Hourglass class="w-3 h-3" /></template>

    <form v-if="view" class="space-y-4" @submit.prevent="confirm">
      <div v-if="view.options.length" class="flex flex-wrap gap-2">
        <button
          v-for="(entry, index) in view.options"
          :key="index"
          type="button"
          class="tw-prompt-action tw-prompt-action--ghost time-option"
          :class="{ 'is-active': option === entry }"
          :aria-pressed="option === entry"
          :disabled="busy"
          @click="chooseOption(entry)"
        >{{ entry.label }}</button>
      </div>

      <RestDurationSlider
        ref="sliderRef"
        slider-label="How far to move the time"
        :model-value="ticks"
        :min="free?.min ?? 0"
        :max="free?.max ?? 0"
        :step="free?.step ?? 1"
        :fixed="!free"
        :label="label"
        :minutes="ticks"
        :game-time="gameTime"
        :busy="busy"
        @update:model-value="onSlide"
        @confirm="confirm"
      />

      <div class="flex flex-wrap items-center justify-between gap-3">
        <p class="tw-prompt-hint">{{ hint }}</p>
        <button type="submit" class="tw-prompt-action ml-auto" :disabled="busy || !ticks">
          <component :is="goesBack ? History : Hourglass" class="w-4 h-4" />
          {{ goesBack ? 'Turn time back' : 'Let time pass' }}
        </button>
      </div>
    </form>
  </InlinePromptPanel>
</template>

<style scoped>
.time-option {
  padding: 0.45rem 0.8rem;
}

.time-option.is-active {
  border-color: var(--tw-accent);
  background: color-mix(in srgb, var(--tw-accent) 22%, transparent);
}
</style>
