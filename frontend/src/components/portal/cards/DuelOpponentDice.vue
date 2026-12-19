<script setup lang="ts">
import { computed, type Component } from 'vue'
import { Flame, Skull, Sparkles, Swords } from 'lucide-vue-next'
import type { DieUse, LoggedDice, LoggedDie } from '@/utils/duelDice'
import DuelDieFace from './DuelDieFace.vue'

/** The opponent's roll in its status panel: spent dice are dimmed and show what they were used for. */
const props = defineProps<{ name: string; dice: LoggedDice }>()

const USES: Record<DieUse, { icon: Component; label: string }> = {
  attack: { icon: Swords, label: 'Attack' },
  ability: { icon: Sparkles, label: 'Ability' },
  ember: { icon: Flame, label: 'Ember' },
  sacrifice: { icon: Skull, label: 'Sacrificed' },
}

const status = computed(() => {
  if (props.dice.dice.length === 0) return 'Dice not rolled yet'
  const left = props.dice.dice.filter((die) => !die.use).length
  return props.dice.turnOver ? `Last turn, ${left} unused` : `${left} of ${props.dice.dice.length} dice left`
})

function useLabel(die: LoggedDie): string {
  if (!die.use) return ''
  const label = USES[die.use].label
  return die.star_value ? `${label} ${die.star_value}` : label
}
</script>

<template>
  <div class="flex items-center gap-1.5 h-full" role="group" :aria-label="`Dice of ${name}: ${status}`">
    <span v-if="dice.dice.length === 0" class="text-xs text-slate-300">{{ status }}</span>
    <span v-for="(die, idx) in dice.dice" :key="idx" class="duel-mini-die relative inline-flex">
      <span :class="{ 'opacity-40': die.use }"><DuelDieFace :die="die" /></span>
      <span
        v-if="die.use"
        class="absolute inset-0 flex items-center justify-center text-white"
        role="img"
        :aria-label="useLabel(die)"
      >
        <component :is="USES[die.use].icon" class="w-5 h-5" aria-hidden="true" />
      </span>
    </span>
  </div>
</template>

<style scoped>
/* The die faces are drawn for the player's tray; the panel shows the same faces smaller. */
.duel-mini-die {
  zoom: 0.72;
}

/* Too small to read here; the die's shape and label tell its sides. */
.duel-mini-die :deep(.tw-die-sides) {
  display: none;
}
</style>
