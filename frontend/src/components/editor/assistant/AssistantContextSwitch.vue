<script setup lang="ts">
import { computed } from 'vue'
import type { AssistantEstimate, ContextLevel } from '@/services/assistantService'
import { formatTokens } from '@/composables/regionBuilder/regionBuilderForm'
import UiToggle from '@/components/ui/UiToggle.vue'

/** Chooses how much of the adventure the assistant reads, with the estimated size of the next message. */
const level = defineModel<ContextLevel>({ required: true })
const props = defineProps<{
  estimate: AssistantEstimate | null
  /** Tokens of the conversation that goes along. */
  conversation: number
}>()

const whole = computed({
  get: () => level.value === 'adventure',
  set: (on: boolean) => (level.value = on ? 'adventure' : 'page'),
})
const description = computed(() => {
  if (!props.estimate) return 'Reads every element in full. Uses more tokens.'
  const size = (key: ContextLevel): string => formatTokens(props.estimate![key] + props.conversation)
  const other = size(whole.value ? 'page' : 'adventure').replace(' tokens', '')
  return `${size(level.value)} per message, ${other} when ${whole.value ? 'off' : 'on'}`
})
</script>

<template>
  <UiToggle v-model="whole" label="Read the whole adventure" :description="description" />
</template>
