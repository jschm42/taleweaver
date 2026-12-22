<script setup lang="ts">
import { Star } from 'lucide-vue-next'
import DiceBadge from '@/components/game/immersive/dice/DiceBadge.vue'

/** A rolled die as both sides of the duel show it: its value, or a star for the joker face. */
defineProps<{ die: { sides: number; raw_value: number | 'STAR'; is_star: boolean } }>()
</script>

<template>
  <span
    v-if="die.is_star"
    class="tw-duel-star inline-flex items-center justify-center w-9 h-9 rounded-md bg-amber-400/20 border border-amber-300/60 text-amber-200"
    role="img"
    :aria-label="`Star joker die d${die.sides}`"
  >
    <Star class="w-5 h-5" />
  </span>
  <DiceBadge
    v-else
    :value="typeof die.raw_value === 'number' ? die.raw_value : 1"
    :sides="die.sides"
    :is-crit="die.raw_value === die.sides"
    :is-fumble="die.raw_value === 1"
    still
  />
</template>
