<script setup lang="ts">
/**
 * A deck or card pack as a 2:3 tile: the cover fills it, and a dark fade at the bottom carries
 * the title and details, like on a card (`CardTile.vue`). It hints at a deck box: the
 * cover is the front, with a top and a side face, the edge of the lid and a thumb notch.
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
  <article class="deck-box group relative aspect-[2/3] w-full">
    <span class="box-top absolute inset-x-0 top-0" aria-hidden="true" />
    <span class="box-side absolute bottom-0 right-0" aria-hidden="true" />

    <div
      class="box-front absolute bottom-0 left-0 overflow-hidden border border-wb-line-strong bg-wb-raised group-focus-within:border-wb-muted group-hover:border-wb-muted"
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

      <span class="box-lid pointer-events-none absolute inset-x-0 top-0 h-12" aria-hidden="true" />
      <span
        class="pointer-events-none absolute left-1/2 top-0 h-3 w-8 -translate-x-1/2 rounded-b-full border border-t-0 border-wb-muted bg-wb-canvas"
        aria-hidden="true"
      />

      <div
        v-if="$slots.badges"
        class="absolute inset-x-0 top-0 flex flex-wrap justify-end gap-1 bg-gradient-to-b from-wb-canvas/80 via-wb-canvas/35 to-transparent px-3 pb-8 pt-4"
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
    </div>

    <button
      v-if="clickable"
      type="button"
      :aria-label="`Open ${title}`"
      class="absolute inset-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
      @click="$emit('open')"
    />
  </article>
</template>

<style scoped>
.deck-box {
  --depth: 0.75rem;
}

.box-front {
  top: var(--depth);
  right: var(--depth);
}

.box-top {
  height: var(--depth);
  clip-path: polygon(var(--depth) 0, 100% 0, calc(100% - var(--depth)) 100%, 0 100%);
  background: rgb(var(--wb-faint));
}

.box-side {
  top: var(--depth);
  width: var(--depth);
  /* Skewed as a whole, so the edge of the lid runs back at the same angle as the box. */
  transform: skewY(-45deg);
  transform-origin: top left;
  background: linear-gradient(
    rgb(var(--wb-faint) / 0.75) 3rem,
    rgb(var(--wb-canvas)) 3rem calc(3rem + 2px),
    rgb(var(--wb-faint) / 0.55) calc(3rem + 2px)
  );
}

.box-lid {
  border-bottom: 1px solid rgb(var(--wb-canvas) / 0.8);
  box-shadow: 0 1px 0 rgb(var(--wb-strong) / 0.25);
  background: rgb(var(--wb-strong) / 0.06);
}
</style>
