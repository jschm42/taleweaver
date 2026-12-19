<script setup lang="ts">
import { Skull } from 'lucide-vue-next'
import type { SacrificeOffer } from '@/utils/duelActions'

/** The sacrifice abilities on the board, and the confirmation while dice are being chosen. */
defineProps<{
  offers: SacrificeOffer[]
  active: SacrificeOffer | null
  pickedCount: number
  locked: boolean
}>()

const emit = defineEmits<{
  start: [offer: SacrificeOffer]
  confirm: []
  cancel: []
}>()
</script>

<template>
  <div v-if="active" class="basis-full flex flex-wrap items-center gap-2 text-xs" role="status">
    <span class="text-rose-100">
      <strong>{{ active.fighterName }}</strong> – {{ active.text }}
      Choose {{ active.diceCost === 1 ? 'a die' : 'dice' }} below ({{ pickedCount }} of {{ active.diceCost }}).
    </span>
    <button
      type="button"
      class="rounded-md bg-rose-500 px-2.5 py-1 font-semibold text-white hover:bg-rose-400 disabled:opacity-40"
      :disabled="locked || pickedCount !== active.diceCost"
      @click="emit('confirm')"
    >
      Sacrifice
    </button>
    <button
      type="button"
      class="rounded-md border border-slate-600 px-2.5 py-1 font-semibold text-slate-200 hover:bg-slate-800"
      @click="emit('cancel')"
    >
      Cancel
    </button>
  </div>
  <div v-else-if="offers.length > 0" class="basis-full flex flex-wrap items-center gap-1.5">
    <button
      v-for="offer in offers"
      :key="offer.key"
      type="button"
      class="inline-flex items-center gap-1.5 rounded-md border border-rose-400/45 bg-rose-500/15 px-2 py-1 text-left text-xs text-rose-100 hover:bg-rose-500/30 disabled:opacity-40"
      :disabled="locked"
      @click="emit('start', offer)"
    >
      <Skull class="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
      <span><strong>{{ offer.fighterName }}</strong> – {{ offer.text }}</span>
    </button>
  </div>
</template>
