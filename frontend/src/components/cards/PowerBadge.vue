<script setup lang="ts">
import { computed } from 'vue'
import { Gauge } from 'lucide-vue-next'
import type { PowerRating } from '@/types/cards'
import { POWER_LABELS, powerRating } from '@/utils/cardPower'
import UiBadge, { type BadgeTone } from '@/components/ui/UiBadge.vue'

/** The power of a card or the average of a deck; 100 is the typical card for its price. */
const props = defineProps<{
  power: number
  /** Also says what the number means, e.g. "Overpowered". */
  verbose?: boolean
}>()

const TONES: Record<PowerRating, BadgeTone> = {
  WEAK: 'info',
  FAIR: 'neutral',
  STRONG: 'warn',
  OVERPOWERED: 'danger',
}

const rating = computed(() => powerRating(props.power))
</script>

<template>
  <UiBadge :tone="TONES[rating]" role="img" :aria-label="`Power ${power}: ${POWER_LABELS[rating]}`">
    <Gauge class="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
    <span>{{ power }}</span>
    <span v-if="verbose">{{ POWER_LABELS[rating] }}</span>
  </UiBadge>
</template>
