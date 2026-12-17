<script setup lang="ts">
import { ImagePlus, RefreshCw } from 'lucide-vue-next'
import UiButton from '@/components/ui/UiButton.vue'
import type { TileSize } from '@/composables/editor/useListState'

/** One item group of the Items page: heading with counts, image batch actions and the tile grid. */
defineProps<{
  title: string
  shown: number
  total: number
  size: TileSize
  /** The batch actions draw images for all items of the group, not only the shown ones. */
  imageActions: boolean
  isGenerating: boolean
  hint?: string
}>()
const emit = defineEmits<{ generate: [missingOnly: boolean] }>()

const GRID: Record<TileSize, string> = {
  sm: 'grid-cols-4 md:grid-cols-6 lg:grid-cols-8 xl:grid-cols-10',
  md: 'grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 xl:grid-cols-6',
  lg: 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4',
}
</script>

<template>
  <section class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h3 class="wb-subheading">
        {{ title }} <span class="tabular-nums text-wb-muted">({{ shown === total ? total : `${shown} / ${total}` }})</span>
      </h3>
      <div v-if="imageActions" class="flex gap-2">
        <UiButton variant="ai" size="sm" :icon="ImagePlus" :loading="isGenerating" @click="emit('generate', true)">Generate missing</UiButton>
        <UiButton variant="ai" size="sm" :icon="RefreshCw" :disabled="isGenerating" @click="emit('generate', false)">Regenerate all</UiButton>
      </div>
      <p v-else-if="hint" class="wb-hint">{{ hint }}</p>
    </div>
    <div :class="['grid gap-3', GRID[size]]"><slot /></div>
  </section>
</template>
