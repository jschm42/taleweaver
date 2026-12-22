<script setup lang="ts">
import { computed } from 'vue'
import { Bookmark, Infinity as InfinityIcon } from 'lucide-vue-next'
import type { CardDefinition } from '@/types/cards'
import { SEAL_SLOTS, sealDuration, type LoggedSeal } from '@/utils/duelSeals'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'

/** The seal slots of one side, a column right of its paths. Empty slots are faint outlines. */
const props = defineProps<{
  label: string
  seals: LoggedSeal[]
  catalog: Record<string, CardDefinition>
  /** The seals that answer the current move; they glow. */
  choosable?: string[]
  /** What choosing one does to it. */
  verb: 'Replace' | 'Break'
}>()

const emit = defineEmits<{
  select: [seal: LoggedSeal]
  hover: [seal: LoggedSeal | null, event: MouseEvent | null]
}>()

const emptySlots = computed(() => Math.max(0, SEAL_SLOTS - props.seals.length))

const filled = computed(() =>
  props.seals.map((seal) => {
    const raw = props.catalog[seal.cardId]?.image_url
    const glows = props.choosable?.includes(seal.uid) ?? false
    const text = `${seal.name}, ${sealDuration(seal.turnsLeft).toLowerCase()}`
    return {
      seal,
      glows,
      art: raw && hasRenderableImagePath(raw) ? getImageUrl(raw) : null,
      text: glows ? `${props.verb} ${text}` : text,
    }
  }),
)
</script>

<template>
  <ul class="flex h-full w-full flex-col items-stretch gap-1.5" :aria-label="label">
    <li v-for="{ seal, glows, art, text } in filled" :key="seal.uid" class="min-h-0 flex-1">
      <button
        type="button"
        class="tw-duel-seal pointer-events-auto relative block h-full w-full overflow-hidden"
        :class="{ 'is-choosable': glows }"
        :aria-label="text"
        @click="emit('select', seal)"
        @contextmenu.prevent="emit('select', seal)"
        @mousemove="emit('hover', seal, $event)"
        @mouseleave="emit('hover', null, null)"
      >
        <img v-if="art" :src="art" alt="" class="h-full w-full object-cover object-top" draggable="false" />
        <Bookmark v-else class="mx-auto h-1/2 w-1/2" aria-hidden="true" />
        <span class="tw-duel-seal-turns absolute bottom-0 right-0 flex h-4 min-w-4 items-center justify-center px-0.5 text-[11px] font-bold leading-none">
          <InfinityIcon v-if="seal.turnsLeft === null" class="h-3 w-3" aria-hidden="true" />
          <template v-else>{{ seal.turnsLeft }}</template>
        </span>
      </button>
    </li>
    <li v-for="slot in emptySlots" :key="`empty-${slot}`" class="tw-duel-seal-empty min-h-0 flex-1" aria-hidden="true" />
  </ul>
</template>
