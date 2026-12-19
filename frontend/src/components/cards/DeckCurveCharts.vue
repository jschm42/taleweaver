<script setup lang="ts">
import { computed } from 'vue'
import type { DeckValidationResult } from '@/types/cards'

const props = defineProps<{
  validation: DeckValidationResult
}>()

const costs = computed(() => {
  const entries = [0, 1, 2, 3, 4, 5, 6, 7].map((cost) => ({
    cost,
    count: props.validation.cost_curve[String(cost)] || 0,
  }))
  const max = Math.max(1, ...entries.map((e) => e.count))
  return entries.map((e) => ({ ...e, pct: Math.round((e.count / max) * 100) }))
})

const kinds = computed(() => {
  const total = Math.max(1, props.validation.total_cards)
  return [
    { key: 'FIGHTER', label: 'Fighters', count: props.validation.kind_counts.FIGHTER || 0 },
    { key: 'TRICK', label: 'Tricks', count: props.validation.kind_counts.TRICK || 0 },
    { key: 'SEAL', label: 'Seals', count: props.validation.kind_counts.SEAL || 0 },
  ].map((k) => ({ ...k, pct: Math.round((k.count / total) * 100) }))
})
</script>

<template>
  <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
    <div class="rounded-md border border-wb-line bg-wb-canvas p-3 space-y-2">
      <div class="wb-label text-wb-text">Ember cost curve</div>
      <div class="grid grid-cols-8 gap-1.5 items-end h-20 pt-2">
        <div v-for="bar in costs" :key="bar.cost" class="flex flex-col items-center gap-1 h-full justify-end">
          <span class="wb-hint text-wb-muted">{{ bar.count }}</span>
          <div class="w-full bg-wb-surface rounded-md overflow-hidden flex-1 flex items-end min-h-[4px]">
            <div class="w-full bg-wb-accent rounded-md transition-all" :style="{ height: `${bar.pct}%` }" />
          </div>
          <span class="wb-hint text-wb-text">{{ bar.cost }}</span>
        </div>
      </div>
    </div>

    <div class="rounded-md border border-wb-line bg-wb-canvas p-3 space-y-2">
      <div class="wb-label text-wb-text">Card kinds</div>
      <div class="space-y-2 pt-1">
        <div v-for="item in kinds" :key="item.key" class="space-y-0.5">
          <div class="flex justify-between wb-hint">
            <span class="text-wb-text">{{ item.label }}</span>
            <span class="text-wb-muted">{{ item.count }}</span>
          </div>
          <div class="h-2 rounded-md bg-wb-surface overflow-hidden">
            <div class="h-full bg-wb-info rounded-md transition-all" :style="{ width: `${item.pct}%` }" />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
