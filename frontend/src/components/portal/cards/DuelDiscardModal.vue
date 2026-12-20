<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { X } from 'lucide-vue-next'
import CardTile from '@/components/cards/CardTile.vue'
import type { CardDefinition } from '@/types/cards'

/** The cards of one discard pile, the latest first. Both piles are open to both players. */
const props = defineProps<{
  title: string
  cardIds: string[]
  catalog: Record<string, CardDefinition>
}>()

const emit = defineEmits<{ close: []; inspect: [card: CardDefinition] }>()

const closeButton = ref<HTMLButtonElement | null>(null)
let opener: HTMLElement | null = null

const cards = computed(() =>
  [...props.cardIds].reverse().flatMap((id) => (props.catalog[id] ? [props.catalog[id]] : [])),
)

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') emit('close')
}

onMounted(() => {
  opener = document.activeElement as HTMLElement | null
  closeButton.value?.focus()
  document.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown)
  opener?.focus()
})
</script>

<template>
  <Teleport to="body">
    <div
      class="fixed inset-0 z-[230] flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      :aria-label="title"
      @click.self="emit('close')"
    >
      <div class="relative max-h-[85vh] w-full max-w-3xl overflow-y-auto rounded-2xl border border-slate-700/80 bg-slate-950 p-5 text-slate-100 shadow-2xl">
        <button
          ref="closeButton"
          type="button"
          class="absolute right-3.5 top-3.5 inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-700/80 bg-slate-900 text-slate-300 transition-colors hover:border-slate-500 hover:text-white"
          aria-label="Close discard pile"
          @click="emit('close')"
        >
          <X class="h-4 w-4" />
        </button>
        <h3 class="pr-10 text-lg font-bold text-white">{{ title }}</h3>
        <p class="mt-1 text-sm text-slate-400">
          {{ cards.length === 0 ? 'No cards yet. Fallen fighters, played tricks and expired seals end up here.' : `${cards.length} ${cards.length === 1 ? 'card' : 'cards'}, the latest first.` }}
        </p>
        <div v-if="cards.length > 0" class="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <button
            v-for="(card, index) in cards"
            :key="`${card.id}-${index}`"
            type="button"
            class="rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
            :aria-label="`Show ${card.name}`"
            @click="emit('inspect', card)"
          >
            <CardTile :card="card" size="sm" />
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>
