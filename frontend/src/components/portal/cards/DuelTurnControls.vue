<script setup lang="ts">
import { Flag, Hourglass, Swords } from 'lucide-vue-next'

/** Ends the turn or gives up, at the right end of the hand. */
defineProps<{
  myTurn: boolean
  locked: boolean
  canConcede: boolean
  /** No card or die can be played any more: the button asks for attention. */
  nothingLeft: boolean
}>()

const emit = defineEmits<{ endTurn: []; concede: [] }>()
</script>

<template>
  <div class="tw-duel-turn-controls flex w-[104px] shrink-0 flex-col items-stretch justify-center gap-3 lg:w-[132px]">
    <button
      type="button"
      class="tw-duel-end-turn"
      :class="{ 'is-calling': nothingLeft }"
      :disabled="locked"
      @click="emit('endTurn')"
    >
      <component :is="myTurn ? Swords : Hourglass" class="h-7 w-7" aria-hidden="true" />
      <span>End Turn</span>
    </button>
    <button
      type="button"
      class="tw-duel-button tw-duel-tone-danger inline-flex items-center justify-center gap-1 px-2.5 py-1.5 text-xs font-semibold"
      :disabled="!canConcede"
      @click="emit('concede')"
    >
      <Flag class="h-3.5 w-3.5" aria-hidden="true" /> Concede
    </button>
  </div>
</template>
