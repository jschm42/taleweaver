<script setup lang="ts">
import { computed } from 'vue'
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import UiField from '@/components/ui/UiField.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import { ATTITUDE_LABELS } from '@/utils/attitude'

const ef = useEntityFormContext()

const OPTIONS: { value: string; label: string }[] = [
  { value: '', label: 'None' },
  ...ATTITUDE_LABELS.map(({ value, label }) => ({ value: String(value), label })),
]

const attitude = computed<string>({
  get: () => String(ef.localForm.attitude ?? ''),
  set: (value) => {
    ef.localForm.attitude = value === '' ? '' : Number(value)
  },
})
</script>

<template>
  <UiField
    v-if="ef.type === 'npc'"
    label="Attitude"
    hint="How this character feels about the hero when the game starts. It changes with what the hero does."
    info="Rule mode RPG only. Each step makes dice checks on this character easier or harder by 2. At the first meeting, and after an insult or a favour, the game rolls how the character reacts, unless a script already decides it. Choose None for monsters and extras."
  >
    <UiSegmented v-model="attitude" :options="OPTIONS" label="Attitude towards the hero" />
  </UiField>
</template>
