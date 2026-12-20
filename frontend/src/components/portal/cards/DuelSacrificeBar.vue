<script setup lang="ts">
import { Skull } from 'lucide-vue-next'
import type { SacrificeOffer } from '@/utils/duelActions'

/** The sacrifice abilities the player can pay for now. */
defineProps<{ offers: SacrificeOffer[]; locked: boolean }>()

const emit = defineEmits<{ start: [offer: SacrificeOffer] }>()
</script>

<template>
  <div v-if="offers.length > 0" class="flex items-center gap-1.5">
    <button
      v-for="offer in offers"
      :key="offer.key"
      type="button"
      class="inline-flex items-center gap-1.5 tw-duel-button tw-duel-tone-danger px-2 py-1 text-left text-xs"
      :disabled="locked"
      @click="emit('start', offer)"
    >
      <Skull class="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
      <span><strong>{{ offer.fighterName }}</strong> – {{ offer.text }}</span>
    </button>
  </div>
</template>
