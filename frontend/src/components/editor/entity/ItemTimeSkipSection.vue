<script setup lang="ts">
/** What a bed, a campfire or a strange clock offers: prepared times, a free choice, its effects. */
import { computed } from 'vue'
import { Plus, Trash2 } from 'lucide-vue-next'
import RestEffectsFields from '@/components/editor/resting/RestEffectsFields.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSection from '@/components/ui/UiSection.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import { useEditor } from '@/composables/editor/editorContext'
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import {
  DURATION_EXAMPLES,
  DURATION_MAX,
  MAX_TIME_SKIP_OPTIONS,
  OPTION_LABEL_MAX,
  isLength,
  isSkipDuration,
  readRestEffects,
  readResting,
  readTimeSkip,
  type TimeSkipConfig,
  type TimeSkipOptionConfig,
} from '@/utils/restSettings'
import { isUnitsSystem, type TimeForm } from '@/utils/timeSettings'

const ef = useEntityFormContext()
const editor = useEditor()

const isUnits = computed(() => isUnitsSystem(editor.form as TimeForm))
const config = computed(() => readTimeSkip(ef.localForm.time_skip))
const isEmpty = computed(() => !config.value.options.length && !config.value.free_choice)

function update(patch: Partial<TimeSkipConfig>): void {
  ef.localForm.time_skip = { ...config.value, ...patch }
}

function setOption(index: number, patch: Partial<TimeSkipOptionConfig>): void {
  update({ options: config.value.options.map((entry, at) => (at === index ? { ...entry, ...patch } : entry)) })
}

const addOption = (): void => update({ options: [...config.value.options, { label: '', duration: '' }] })
const removeOption = (index: number): void =>
  update({ options: config.value.options.filter((_, at) => at !== index) })

function durationError(duration: string): string | undefined {
  if (isSkipDuration(duration, isUnits.value)) return undefined
  return isUnits.value ? 'A number of units, e.g. 4 or -4.' : 'e.g. 6h, until morning or -2h.'
}

const rangeError = (value: string): string | undefined =>
  isLength(value) ? undefined : 'A duration such as 30m, 8h or -24h.'

/** Own effects start with what the adventure's resting rules say. */
function setOwnEffects(own: boolean): void {
  const resting = readResting((editor.form as TimeForm).time_config?.resting)
  update({ effects: own ? readRestEffects(resting.effects) : null })
}
</script>

<template>
  <UiSection
    v-if="ef.currentItemType === 'TIME_SKIP'"
    title="Rest and time skips"
    description="The player uses the item and picks one of these times. A negative duration turns the clock back."
    class="border-t border-wb-line pt-6"
  >
    <UiNotice v-if="!editor.form.clock_enabled" tone="warn" title="The in-game clock is off">
      Without the clock this item does nothing. Switch it on under Time & pacing.
    </UiNotice>

    <div class="space-y-3">
      <div
        v-for="(option, index) in config.options"
        :key="index"
        class="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-3 rounded-xl border border-wb-line p-3 sm:grid-cols-[minmax(0,1fr)_14rem_auto]"
      >
        <UiField label="Text on the button" class="col-span-2 sm:col-span-1">
          <UiInput
            :model-value="option.label"
            :maxlength="OPTION_LABEL_MAX"
            :placeholder="isUnits ? 'e.g. Rest for 4 units' : 'e.g. Sleep until morning'"
            @update:model-value="(value) => setOption(index, { label: String(value ?? '') })"
          />
        </UiField>
        <UiField label="Duration" :error="durationError(option.duration)">
          <UiInput
            :model-value="option.duration"
            :maxlength="DURATION_MAX"
            :placeholder="isUnits ? '4' : 'until morning'"
            @update:model-value="(value) => setOption(index, { duration: String(value ?? '') })"
          />
        </UiField>
        <UiIconButton class="mt-6" :icon="Trash2" label="Remove this time" variant="danger" @click="removeOption(index)" />
      </div>
      <p class="wb-hint">
        {{ isUnits ? 'Durations count time units, e.g. 4; -4 goes back.' : `Durations: ${DURATION_EXAMPLES}.` }}
      </p>
      <UiButton :icon="Plus" size="sm" :disabled="config.options.length >= MAX_TIME_SKIP_OPTIONS" @click="addOption">
        Add time
      </UiButton>
    </div>

    <UiToggle
      :model-value="config.free_choice"
      label="Free choice"
      description="The player may also pick any time within a range."
      @update:model-value="(value: boolean) => update({ free_choice: value })"
    />
    <div v-if="config.free_choice" class="grid grid-cols-2 gap-4 sm:max-w-md">
      <UiField label="From" hint="Negative: back in time." :error="rangeError(config.min_duration)">
        <UiInput
          :model-value="config.min_duration"
          :maxlength="DURATION_MAX"
          @update:model-value="(value) => update({ min_duration: String(value ?? '') })"
        />
      </UiField>
      <UiField label="To" :error="rangeError(config.max_duration)">
        <UiInput
          :model-value="config.max_duration"
          :maxlength="DURATION_MAX"
          @update:model-value="(value) => update({ max_duration: String(value ?? '') })"
        />
      </UiField>
    </div>
    <p v-if="isEmpty" class="wb-hint !text-wb-danger-text">Add at least one time or allow the free choice.</p>

    <UiToggle
      :model-value="config.effects !== null"
      label="Own recovery and status effects"
      description="Off: the adventure's values from the Resting page apply."
      @update:model-value="setOwnEffects"
    />
    <RestEffectsFields
      v-if="config.effects"
      :model-value="config.effects"
      :is-units="isUnits"
      @update:model-value="(effects) => update({ effects })"
    />
  </UiSection>
</template>
