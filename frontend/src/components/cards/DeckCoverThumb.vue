<script setup lang="ts">
import { Layers } from 'lucide-vue-next'
import type { DeckCover } from '@/types/cards'
import { getImageUrl } from '@/utils/game_icons'

/** Small 2:3 deck cover for lists, with a placeholder while the deck has no artwork. */
defineProps<{ cover: DeckCover }>()
</script>

<template>
  <img
    v-if="cover.image_url"
    :src="getImageUrl(cover.image_url)"
    alt=""
    loading="lazy"
    class="aspect-[2/3] w-20 shrink-0 self-start rounded-md border border-wb-line object-cover"
  />
  <div
    v-else
    class="flex aspect-[2/3] w-20 shrink-0 items-center justify-center self-start rounded-md border border-dashed border-wb-line bg-wb-canvas"
  >
    <Layers class="h-5 w-5 text-wb-muted" aria-hidden="true" />
  </div>
</template>
