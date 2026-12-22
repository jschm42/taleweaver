<script setup lang="ts">
import { computed } from 'vue'
import { ImageOff } from 'lucide-vue-next'
import type { ImportCoreCard } from '@/types/cardPackages'

/** The core cards of an imported deck. They are on the server already; pictures may be new. */
const props = defineProps<{ cards: ImportCoreCard[] }>()

const taken = computed(() => props.cards.filter((card) => card.takes_picture).length)
const hint = computed(() => {
  if (taken.value > 0) {
    return `You have these cards already. ${taken.value} without a picture of yours ${taken.value === 1 ? 'takes' : 'take'} the one from the file.`
  }
  if (props.cards.some((card) => card.thumbnail)) return 'You have these cards already and keep your own pictures.'
  return 'You have these cards already.'
})
</script>

<template>
  <section class="space-y-2" aria-label="Core cards of the deck">
    <div>
      <h4 class="wb-subheading">Core cards</h4>
      <p class="wb-hint">{{ hint }}</p>
    </div>
    <ul class="grid max-h-64 grid-cols-1 gap-1.5 overflow-y-auto pr-1 sm:grid-cols-2">
      <li
        v-for="card in cards"
        :key="card.card_id"
        class="flex items-center gap-3 rounded-md border border-wb-line px-3 py-2"
      >
        <img v-if="card.thumbnail" :src="card.thumbnail" alt="" class="h-14 w-10 shrink-0 rounded-md object-cover" />
        <span v-else class="flex h-14 w-10 shrink-0 items-center justify-center rounded-md bg-wb-canvas">
          <ImageOff class="h-4 w-4 text-wb-muted" aria-hidden="true" />
        </span>
        <div class="min-w-0">
          <div class="wb-label truncate">{{ card.count }} &times; {{ card.name }}</div>
          <div v-if="card.takes_picture" class="wb-hint">New picture</div>
          <div v-else-if="card.thumbnail" class="wb-hint">Your picture stays</div>
        </div>
      </li>
    </ul>
  </section>
</template>
