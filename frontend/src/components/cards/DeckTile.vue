<script setup lang="ts">
/**
 * A deck or card pack as a 2:3 tile: the cover fills it, and a dark fade at the bottom carries
 * the title and details, like on a card (`CardTile.vue`).
 */
import { computed } from 'vue'
import { Layers } from 'lucide-vue-next'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'

const props = defineProps<{
  title: string
  coverUrl: string | null
  /** The whole tile opens the item; buttons in the slots keep their own click. */
  clickable?: boolean
}>()

defineEmits<{ open: [] }>()

const image = computed(() =>
  props.coverUrl && hasRenderableImagePath(props.coverUrl) ? getImageUrl(props.coverUrl) : '',
)
</script>

<template>
  <article
    class="group relative aspect-[2/3] w-full overflow-hidden rounded-xl border border-wb-line bg-wb-raised focus-within:border-wb-line-strong hover:border-wb-line-strong"
  >
    <img
      v-if="image"
      :src="image"
      alt=""
      loading="lazy"
      class="absolute inset-0 h-full w-full object-cover object-top transition-transform duration-300"
      :class="clickable ? 'group-hover:scale-105' : ''"
    />
    <span v-else class="absolute inset-0 flex items-start justify-center pt-[28%]">
      <Layers class="h-12 w-12 text-wb-faint" aria-hidden="true" />
    </span>

    <div
      v-if="$slots.badges"
      class="absolute inset-x-0 top-0 flex flex-wrap justify-end gap-1 bg-gradient-to-b from-wb-canvas/80 via-wb-canvas/35 to-transparent px-3 pb-8 pt-2.5"
    >
      <slot name="badges" />
    </div>

    <div
      class="wb-on-image absolute inset-x-0 bottom-0 flex flex-col gap-1.5 bg-gradient-to-t from-wb-canvas via-wb-canvas/85 to-transparent px-3 pb-3 pt-20"
    >
      <h3 class="wb-subheading line-clamp-2 break-words text-wb-strong">{{ title }}</h3>
      <slot />
      <div v-if="$slots.actions" class="relative z-10 flex flex-wrap gap-2 pt-1">
        <slot name="actions" />
      </div>
    </div>

    <button
      v-if="clickable"
      type="button"
      :aria-label="`Open ${title}`"
      class="absolute inset-0 rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-wb-accent"
      @click="$emit('open')"
    />
  </article>
</template>
