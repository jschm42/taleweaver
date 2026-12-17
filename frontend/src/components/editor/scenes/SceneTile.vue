<script setup lang="ts">
/** One scene card of the Scenes page with its menu; a click on the card opens the scene. */
import type { TileSize } from '@/composables/editor/useListState'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiMenu, { type MenuItem } from '@/components/ui/UiMenu.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import SceneImage from './SceneImage.vue'
import { sceneTitle, type SceneFacts } from './sceneList'

const props = defineProps<{
  scene: any
  size: TileSize
  facts: SceneFacts
  isStart: boolean
  marks: string[]
  menu: MenuItem[]
  isGenerating: boolean
  imageVersion: number
}>()
const emit = defineEmits<{ open: []; hover: [event: MouseEvent]; leave: [] }>()

function open(): void {
  // The card unmounts without a mouseleave, so the tooltip is closed here.
  emit('leave')
  emit('open')
}

const NAME_CLASS: Record<TileSize, string> = {
  sm: 'wb-label truncate',
  md: 'wb-subheading truncate',
  lg: 'wb-heading line-clamp-2',
}
</script>

<template>
  <div class="group relative aspect-[3/2]">
    <!-- Hover and click belong to the card face, not to the menu beside it. -->
    <div
      class="absolute inset-0 cursor-pointer overflow-hidden rounded-xl border border-wb-line bg-wb-raised transition-colors hover:border-wb-line-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
      role="button"
      tabindex="0"
      :aria-label="`Edit ${sceneTitle(props.scene)}`"
      @mouseenter="emit('hover', $event)"
      @mouseleave="emit('leave')"
      @click="open"
      @keydown.enter="open"
      @keydown.space.prevent="open"
    >
      <SceneImage :path="props.scene.image_url" :version="props.imageVersion" class="transition-transform duration-300 group-hover:scale-105" />
      <div v-if="props.isGenerating" class="absolute inset-0 flex items-center justify-center bg-wb-canvas/60"><UiSpinner /></div>
      <div v-if="props.isStart || (props.size !== 'sm' && props.marks.length)" class="absolute left-2 right-12 top-2 flex flex-wrap gap-1">
        <span v-if="props.isStart" class="rounded-md bg-wb-canvas/80"><UiBadge tone="accent">Start</UiBadge></span>
        <template v-if="props.size !== 'sm'"><UiBadge v-for="mark in props.marks" :key="mark">{{ mark }}</UiBadge></template>
      </div>
      <div class="wb-on-image absolute inset-x-0 bottom-0 bg-gradient-to-t from-wb-canvas via-wb-canvas/80 to-transparent px-3 pb-2 pt-8">
        <span :class="['block text-wb-strong', NAME_CLASS[props.size]]">{{ sceneTitle(props.scene) }}</span>
        <span v-if="props.size !== 'sm'" class="wb-mono block truncate text-wb-muted">{{ props.scene.id }}</span>
        <span v-if="props.size === 'lg'" class="wb-hint block tabular-nums">
          Exits {{ props.facts.exits }} · Characters {{ props.facts.characters }} · Items {{ props.facts.items }}
        </span>
      </div>
    </div>
    <div class="absolute right-2 top-2 rounded-md bg-wb-canvas/80">
      <UiMenu :items="props.menu" :label="`Actions for ${sceneTitle(props.scene)}`" />
    </div>
  </div>
</template>
