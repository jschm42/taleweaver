<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import CardTile from '@/components/cards/CardTile.vue'
import type { CardDefinition } from '@/types/cards'

/** A trick the opponent plays, large in the middle of the board. Any click on the board goes on. */
defineProps<{ card: CardDefinition; opponentName: string }>()

const emit = defineEmits<{ close: [] }>()

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') emit('close')
}

onMounted(() => document.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => document.removeEventListener('keydown', onKeydown))
</script>

<template>
  <div
    class="absolute inset-0 z-20 flex cursor-pointer flex-col items-center justify-center gap-2 bg-slate-950/70"
    @click="emit('close')"
  >
    <p class="text-sm font-semibold text-white" role="status">{{ opponentName }} plays {{ card.name }}</p>
    <div class="w-60 max-w-[80%]"><CardTile :card="card" size="lg" :interactive="false" /></div>
    <button
      type="button"
      class="rounded-md px-3 py-1 text-xs text-slate-200 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
      @click.stop="emit('close')"
    >
      Click to continue
    </button>
  </div>
</template>
