<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { useEditor } from '@/composables/editor/editorContext'
import {
  combineInputToTicks,
  durationUnitOptions,
  getAdventureClockContext,
  splitTicksForInput,
  type DurationUnitKey,
} from '@/utils/tickDuration'

const props = withDefaults(
  defineProps<{
    modelValue: number | null | undefined
    tickMode?: 'time_ticks' | 'turns'
    min?: number
    placeholder?: string
    ariaLabel?: string
  }>(),
  { tickMode: 'time_ticks', min: 0, placeholder: '', ariaLabel: 'Duration' },
)

const emit = defineEmits<{ 'update:modelValue': [value: number | null] }>()

const editor = useEditor()
const clockCtx = computed(() =>
  getAdventureClockContext((editor.form?.time_system ? editor.form : editor.adventure) as any),
)
const unitOptions = computed(() => durationUnitOptions(props.tickMode, clockCtx.value))

const initial = splitTicksForInput(props.modelValue, props.tickMode, clockCtx.value)
const chosenUnit = ref<DurationUnitKey>(initial.unit)

watch(
  [() => props.modelValue, () => props.tickMode, clockCtx],
  ([val, mode, ctx]) => {
    const options = durationUnitOptions(mode, ctx)
    const next = splitTicksForInput(val, mode, ctx)
    if (val != null || !options.some((opt) => opt.value === chosenUnit.value)) {
      chosenUnit.value = next.unit
    }
  },
)

const displayValue = computed<string | number>(() => {
  if (props.modelValue === null || props.modelValue === undefined) return ''
  const split = splitTicksForInput(props.modelValue, props.tickMode, clockCtx.value)
  if (split.unit === chosenUnit.value) return split.value ?? ''
  const factor =
    props.tickMode === 'turns' || chosenUnit.value === 'turns' || chosenUnit.value === 'ticks' || chosenUnit.value === 'minutes'
      ? 1
      : chosenUnit.value === 'hours'
        ? 60
        : chosenUnit.value === 'days'
          ? 1440
          : clockCtx.value.ticksPerUnit
  return Math.round((Number(props.modelValue) / factor) * 100) / 100
})

const inputStep = computed<number | 'any'>(() =>
  chosenUnit.value === 'units' && clockCtx.value.ticksPerUnit > 1 ? 'any' : 1,
)

function onNumberChange(raw: string | number | null): void {
  const str = String(raw ?? '').trim()
  if (str === '') {
    emit('update:modelValue', null)
    return
  }
  const num = Number(str)
  if (Number.isNaN(num)) return
  emit('update:modelValue', combineInputToTicks(num, chosenUnit.value, props.tickMode, clockCtx.value))
}

function onUnitChange(rawUnit: string | number | null): void {
  const nextUnit = String(rawUnit || unitOptions.value[0]?.value || 'minutes') as DurationUnitKey
  chosenUnit.value = nextUnit
  if (props.modelValue === null || props.modelValue === undefined) return
  const curVal = Number(displayValue.value)
  if (!Number.isNaN(curVal) && String(displayValue.value) !== '') {
    emit('update:modelValue', combineInputToTicks(curVal, nextUnit, props.tickMode, clockCtx.value))
  }
}
</script>

<template>
  <div class="flex min-w-0 items-center gap-2">
    <UiInput
      type="number"
      :min="min"
      :step="inputStep"
      :class="[unitOptions.length > 1 ? '!w-24' : '!w-28', 'shrink-0']"
      :placeholder="placeholder"
      :aria-label="ariaLabel"
      :model-value="displayValue"
      @update:model-value="onNumberChange"
    />
    <UiSelect
      v-if="unitOptions.length > 1"
      class="min-w-0 flex-1"
      :model-value="chosenUnit"
      :options="unitOptions"
      :aria-label="`${ariaLabel} unit`"
      @update:model-value="onUnitChange"
    />
    <span v-else class="wb-body shrink-0 text-wb-muted">{{ unitOptions[0]?.label }}</span>
  </div>
</template>
