<script setup lang="ts">
/** Top of the dock's More menu: where the hero is, the in-game time and XP, as in the header. */
import { computed } from 'vue'
import type { GameTimeView } from './gameClockTime'

const props = defineProps<{
  sceneName?: string | null
  activeSequence?: { title?: string; name?: string } | null
  gameTime?: GameTimeView | null
  exp?: number
}>()

const chapter = computed((): string => (props.activeSequence?.title || props.activeSequence?.name || '').trim())
const time = computed((): string => (props.gameTime ? `${props.gameTime.dateShort} ${props.gameTime.time}`.trim() : ''))
</script>

<template>
  <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
    <div class="min-w-0 flex-1">
      <p v-if="chapter" class="truncate text-xs font-bold text-amber-300">{{ chapter }}</p>
      <p class="truncate text-sm font-bold text-white">{{ props.sceneName || 'Unknown Location' }}</p>
      <p class="truncate text-xs tabular-nums text-slate-400">
        <span v-if="time">{{ time }} · </span>{{ props.exp ?? 0 }} XP
      </p>
    </div>
    <slot name="audio" />
  </div>
</template>
