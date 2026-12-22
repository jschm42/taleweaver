<script setup lang="ts">
import { computed } from 'vue'
import CardRulesText from '@/components/cards/CardRulesText.vue'
import { usesOneDie, type MoveStep, type PendingMove } from '@/utils/duelMoves'

/** What the player still has to choose for the move they started. */
const props = defineProps<{ move: PendingMove; step: MoveStep; locked: boolean }>()

const emit = defineEmits<{ confirm: []; cancel: [] }>()

const confirmLabel = computed(() => {
  if (props.move.handIndex !== null) return 'Pay and play'
  return usesOneDie(props.move) ? 'Use ability' : 'Sacrifice'
})

const dicePrompt = computed(() => {
  const { diceCount, diceOptions, picked } = props.move
  if (diceCount === 0) return ''
  if (props.step === 'dice') {
    const noun = diceCount === 1 ? 'a glowing die' : `${diceCount} glowing dice`
    return `Click ${noun} beside your portrait (${picked.length} of ${diceCount}).`
  }
  return diceOptions.length > diceCount ? 'Click another die to pay with that one.' : ''
})

const prompt = computed(() => {
  if (props.step === 'path') return 'Click a glowing path on your side.'
  if (props.step === 'replace') return 'Slots are full. Click the seal to replace.'
  if (props.step === 'break') return 'Click the enemy seal to break.'
  if (props.step === 'target') return 'Click a glowing fighter as the target.'
  return ''
})
</script>

<template>
  <div class="flex w-full min-w-0 items-center gap-2 text-xs" role="status">
    <span class="min-w-0 truncate" :title="move.text || undefined">
      <strong>{{ move.label }}</strong><template v-if="move.ability"> – <CardRulesText :abilities="[move.ability]" /></template>
    </span>
    <span v-if="prompt" class="shrink-0 font-semibold">{{ prompt }}</span>
    <!-- The choice of other dice is only a hint; narrow boards need the room for the buttons. -->
    <span v-if="dicePrompt" class="shrink-0" :class="{ 'hidden xl:inline': step !== 'dice' }">{{ dicePrompt }}</span>
    <button
      v-if="step === 'confirm' || step === 'dice'"
      type="button"
      class="shrink-0 rounded-md bg-rose-600 px-2.5 py-1 font-semibold text-white hover:bg-rose-500 disabled:opacity-40"
      :disabled="locked || step !== 'confirm'"
      @click="emit('confirm')"
    >
      {{ confirmLabel }}
    </button>
    <button type="button" class="tw-duel-button shrink-0 px-2.5 py-1 font-semibold" @click="emit('cancel')">Cancel</button>
  </div>
</template>
