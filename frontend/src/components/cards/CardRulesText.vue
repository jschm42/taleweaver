<script setup lang="ts">
import { computed } from 'vue'
import type { AbilityBlock, CardDefinition } from '@/types/cards'
import CardDice from '@/components/cards/CardDice.vue'
import { abilitySegments, cardSegments } from '@/utils/cardRulesSegments'

/** The rules text of a card, or of some abilities only, with its dice as pictures. */
const props = defineProps<{ card?: CardDefinition; abilities?: AbilityBlock[] }>()

const segments = computed(() => {
  if (props.card) return cardSegments(props.card)
  return (props.abilities ?? []).flatMap((ability, index) => [...(index ? [' '] : []), ...abilitySegments(ability)])
})
</script>

<template>
  <span>
    <template v-for="(segment, index) in segments" :key="index">
      <template v-if="typeof segment === 'string'">{{ segment }}</template>
      <CardDice v-else :need="segment" />
    </template>
  </span>
</template>
