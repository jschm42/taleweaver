<script setup lang="ts">
import { Music } from 'lucide-vue-next'
import type { SkinId } from '@/skins/skinRegistry'
import { findSkin } from '@/skins/skinRegistry'
import { arenaFloor } from '@/utils/arenaFloor'

/** An arena as a tile: a small picture of its board, name and design, and its actions. */
defineProps<{ name: string; design: SkinId; imageUrl: string | null; music: string | null }>()
defineSlots<{ actions?: () => unknown }>()
</script>

<template>
  <article class="flex flex-col overflow-hidden rounded-xl border border-wb-line bg-wb-surface">
    <div class="relative aspect-video overflow-hidden border-b border-wb-line" aria-hidden="true">
      <span class="tw-skin tw-duel tw-duel-preview" :data-skin="design">
        <span v-bind="arenaFloor(imageUrl)" />
        <span class="tw-duel-preview__cards"><i /><i /><i /></span>
      </span>
    </div>
    <div class="flex flex-1 flex-col gap-3 p-4">
      <div class="min-w-0 flex-1 space-y-1">
        <h3 class="wb-subheading truncate">{{ name }}</h3>
        <p class="wb-hint">{{ findSkin(design).label }} design</p>
        <p class="wb-hint flex items-center gap-1.5">
          <Music class="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span class="truncate">{{ music ?? 'No music' }}</span>
        </p>
      </div>
      <div class="flex flex-wrap items-center gap-2"><slot name="actions" /></div>
    </div>
  </article>
</template>
