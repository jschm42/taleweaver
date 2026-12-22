<script setup lang="ts">
import { RotateCcw } from 'lucide-vue-next'
import type { CardFilterState } from '@/types/cards'
import { defaultCardFilters } from '@/utils/cardFilters'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSelect from '@/components/ui/UiSelect.vue'

const props = defineProps<{
  modelValue: CardFilterState
  sets: string[]
  keywords: string[]
  origins: string[]
  imageStyles: string[]
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: CardFilterState): void
}>()

const KIND_OPTIONS = [
  { value: '', label: 'All kinds' },
  { value: 'FIGHTER', label: 'Fighter' },
  { value: 'TRICK', label: 'Trick' },
  { value: 'SEAL', label: 'Seal' },
]

const COST_OPTIONS = [
  { value: '', label: 'Any cost' },
  ...[0, 1, 2, 3, 4, 5, 6, 7].map((c) => ({ value: String(c), label: `${c} Ember` })),
]

const RARITY_OPTIONS = [
  { value: '', label: 'All rarities' },
  { value: 'COMMON', label: 'Common' },
  { value: 'UNCOMMON', label: 'Uncommon' },
  { value: 'RARE', label: 'Rare' },
  { value: 'LEGENDARY', label: 'Legendary' },
]

const DIE_OPTIONS = [
  { value: 'all', label: 'Any die condition' },
  { value: 'die_min', label: 'Minimum roll (die_min)' },
  { value: 'die_exact', label: 'Exact roll (die_exact)' },
  { value: 'pair', label: 'Pair condition' },
  { value: 'star', label: 'Star rolled trigger' },
  { value: 'sacrifice', label: 'Sacrifices dice' },
]

const USAGE_OPTIONS = [
  { value: 'all', label: 'All cards' },
  { value: 'in_deck', label: 'Used in a deck' },
  { value: 'unused', label: 'Unused' },
]

function update<K extends keyof CardFilterState>(key: K, value: CardFilterState[K]): void {
  emit('update:modelValue', { ...props.modelValue, [key]: value })
}

function reset(): void {
  emit('update:modelValue', defaultCardFilters())
}
</script>

<template>
  <div class="rounded-xl border border-wb-line bg-wb-surface p-4 space-y-3">
    <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
      <UiField label="Search">
        <UiInput
          :model-value="modelValue.search"
          placeholder="Name, rules text, or flavor..."
          @update:model-value="(v) => update('search', String(v))"
        />
      </UiField>
      <UiField label="Kind">
        <UiSelect
          :model-value="modelValue.kind"
          :options="KIND_OPTIONS"
          @update:model-value="(v) => update('kind', String(v))"
        />
      </UiField>
      <UiField label="Ember cost">
        <UiSelect
          :model-value="modelValue.cost"
          :options="COST_OPTIONS"
          @update:model-value="(v) => update('cost', String(v))"
        />
      </UiField>
      <UiField label="Rarity">
        <UiSelect
          :model-value="modelValue.rarity"
          :options="RARITY_OPTIONS"
          @update:model-value="(v) => update('rarity', String(v))"
        />
      </UiField>
    </div>

    <div class="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-3 items-end">
      <UiField label="Keyword">
        <UiSelect
          :model-value="modelValue.keyword"
          :options="[{ value: '', label: 'Any keyword' }, ...keywords.map((k) => ({ value: k, label: k.charAt(0) + k.slice(1).toLowerCase() }))]"
          @update:model-value="(v) => update('keyword', String(v))"
        />
      </UiField>
      <UiField label="Die condition">
        <UiSelect
          :model-value="modelValue.dieCondition"
          :options="DIE_OPTIONS"
          @update:model-value="(v) => update('dieCondition', v as CardFilterState['dieCondition'])"
        />
      </UiField>
      <UiField label="Set">
        <UiSelect
          :model-value="modelValue.setId"
          :options="[{ value: '', label: 'All sets' }, ...sets.map((s) => ({ value: s, label: s }))]"
          @update:model-value="(v) => update('setId', String(v))"
        />
      </UiField>
      <UiField label="Origin">
        <UiSelect
          :model-value="modelValue.origin"
          :options="[{ value: '', label: 'All origins' }, ...origins.map((o) => ({ value: o, label: o.charAt(0).toUpperCase() + o.slice(1) }))]"
          @update:model-value="(v) => update('origin', String(v))"
        />
      </UiField>
      <UiField label="Image style">
        <UiSelect
          :model-value="modelValue.imageStyle"
          :options="[{ value: '', label: 'Any style' }, ...imageStyles.map((s) => ({ value: s, label: s }))]"
          @update:model-value="(v) => update('imageStyle', String(v))"
        />
      </UiField>
      <UiField label="Usage">
        <UiSelect
          :model-value="modelValue.usage"
          :options="USAGE_OPTIONS"
          @update:model-value="(v) => update('usage', v as CardFilterState['usage'])"
        />
      </UiField>
    </div>

    <div class="flex justify-end">
      <UiButton variant="ghost" size="sm" :icon="RotateCcw" @click="reset">Reset filters</UiButton>
    </div>
  </div>
</template>
