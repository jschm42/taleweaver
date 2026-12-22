<script setup lang="ts">
import { computed } from 'vue'
import MiniDie from '@/components/game/immersive/dice/MiniDie.vue'
import { needLabel, type DiceNeed } from '@/utils/diceNeed'

/** The dice a card or an ability asks for, one small picture per die; a plus after the last one means "or more". */
const props = defineProps<{ need: DiceNeed }>()

const label = computed(() => needLabel(props.need))
</script>

<template>
  <span class="inline-flex items-center gap-px whitespace-nowrap align-[-0.25em]" role="img" :aria-label="label">
    <template v-for="index in need.count" :key="index">
      <span v-if="need.matching && index > 1" class="wb-hint font-bold leading-none opacity-80" aria-hidden="true">=</span>
      <MiniDie
        :face="need.exact ?? need.min"
        :or-more="need.min !== null && need.exact === null && index === need.count"
        :burning="need.burning"
      />
    </template>
  </span>
</template>
