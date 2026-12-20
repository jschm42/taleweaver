<script setup lang="ts">
import type { DiscardScaling } from '@/types/cards'
import { MAX_DISCARD_STEP } from '@/utils/discardScaling'
import UiField from '@/components/ui/UiField.vue'
import UiSelect from '@/components/ui/UiSelect.vue'

/** Makes the amount of an ability depend on a discard pile. */
const scaling = defineModel<DiscardScaling | null>({ required: true })

defineProps<{ disabled?: boolean }>()

const PILES = [
  { value: '', label: 'Nothing' },
  { value: 'OWN', label: 'Own pile' },
  { value: 'ENEMY', label: 'Rival pile' },
]
const STEPS = Array.from({ length: MAX_DISCARD_STEP }, (_, index) => ({
  value: index + 1,
  label: index === 0 ? '1 card' : `${index + 1} cards`,
}))

function choosePile(raw: string | number | null): void {
  const pile = raw === 'OWN' || raw === 'ENEMY' ? raw : null
  scaling.value = pile ? { pile, cards: scaling.value?.cards ?? 2 } : null
}
</script>

<template>
  <UiField label="Scales with" info="A discard pile that sets the strength: the amount counts once for every set of cards in it when the ability fires.">
    <UiSelect :model-value="scaling?.pile ?? ''" :options="PILES" size="sm" :disabled="disabled" @update:model-value="choosePile" />
  </UiField>
  <UiField v-if="scaling" label="Per">
    <UiSelect
      :model-value="scaling.cards"
      :options="STEPS"
      size="sm"
      :disabled="disabled"
      @update:model-value="(val) => scaling && (scaling = { ...scaling, cards: Number(val ?? 1) })"
    />
  </UiField>
</template>
