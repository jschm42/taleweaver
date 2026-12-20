<script setup lang="ts">
import { Layers } from 'lucide-vue-next'

/** The size of a discard pile, at the corner of its side's portrait; opens the pile. */
defineProps<{ label: string; count: number }>()

const emit = defineEmits<{ open: [] }>()
</script>

<template>
  <button
    type="button"
    class="tw-duel-pile pointer-events-auto inline-flex items-center gap-1 px-2 py-1 text-xs font-bold"
    :aria-label="`${label}: ${count} ${count === 1 ? 'card' : 'cards'}`"
    :title="label"
    @click="emit('open')"
  >
    <Layers class="h-3.5 w-3.5" aria-hidden="true" />{{ count }}
  </button>
</template>
