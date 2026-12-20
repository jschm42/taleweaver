<script setup lang="ts">
import { computed } from 'vue'
import type { AbilityBlock } from '@/types/cards'
import CardAbilityBadge from '@/components/cards/CardAbilityBadge.vue'
import { describeAbility } from '@/utils/cardGlossary'
import { abilityNeed } from '@/utils/diceNeed'

/** One ability in short, with the dice it needs as pictures and its rules in words on hover. */
const props = defineProps<{ ability: AbilityBlock }>()

const info = computed(() => describeAbility(props.ability))
const need = computed(() => abilityNeed(props.ability))
</script>

<template>
  <CardAbilityBadge
    :label="need ? info.shortEffect : info.tag"
    :need="need"
    :title="info.title"
    :description="info.description"
    :details="info.details"
    tone="ai"
  />
</template>
