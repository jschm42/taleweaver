<script setup lang="ts">
/**
 * One library character as a portrait tile: the portrait fills the tile, a dark fade at the
 * bottom carries name, role and tags. Hovering or focusing it asks the overview for the larger
 * preview (`CharacterPreview.vue`).
 */
import { UserRound } from 'lucide-vue-next'
import type { LibraryCharacter } from '@/types/heroes'
import UiBadge from '@/components/ui/UiBadge.vue'

const props = defineProps<{ character: LibraryCharacter; portrait: string }>()

const emit = defineEmits<{
  open: [id: string]
  /** The tile to show the preview next to, or null to hide it. */
  preview: [anchor: HTMLElement | null]
}>()

function show(event: Event): void {
  emit('preview', event.currentTarget as HTMLElement)
}
</script>

<template>
  <button
    type="button"
    class="group relative aspect-[3/4] w-full overflow-hidden rounded-xl border border-wb-line bg-wb-raised text-left transition-colors hover:border-wb-line-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
    :aria-label="`${props.character.sheet.name}${props.character.sheet.role ? `, ${props.character.sheet.role}` : ''}`"
    @click="emit('open', props.character.id)"
    @mouseenter="show"
    @mouseleave="emit('preview', null)"
    @focus="show"
    @blur="emit('preview', null)"
  >
    <img
      v-if="props.portrait"
      :src="props.portrait"
      alt=""
      loading="lazy"
      class="absolute inset-0 h-full w-full object-cover object-top transition-transform duration-300 group-hover:scale-105"
    />
    <span v-else class="absolute inset-0 flex items-start justify-center pt-[22%]">
      <UserRound class="h-12 w-12 text-wb-faint" />
    </span>
    <span class="wb-on-image absolute inset-x-0 bottom-0 flex flex-col gap-1 bg-gradient-to-t from-wb-canvas via-wb-canvas/80 to-transparent px-3 pb-3 pt-16">
      <span class="wb-heading block truncate text-wb-strong">{{ props.character.sheet.name || 'Unnamed' }}</span>
      <span class="wb-hint block truncate">{{ props.character.sheet.role || 'No role' }}</span>
      <span v-if="props.character.sheet.tags.length" class="flex flex-wrap gap-1 pt-1">
        <UiBadge v-for="tag in props.character.sheet.tags.slice(0, 3)" :key="tag">{{ tag }}</UiBadge>
      </span>
    </span>
  </button>
</template>
