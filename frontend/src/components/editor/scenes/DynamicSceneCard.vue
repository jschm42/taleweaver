<script setup lang="ts">
/** A room generated in play behind a dynamic exit: for information only, nothing to edit here. */
import UiBadge from '@/components/ui/UiBadge.vue'
import type { DynamicScene } from './sceneList'

const props = defineProps<{ scene: DynamicScene }>()
</script>

<template>
  <div class="flex flex-col gap-2 rounded-xl border border-dashed border-wb-ai/40 bg-wb-surface p-4">
    <p class="wb-subheading">{{ props.scene.fromSceneLabel }} → {{ props.scene.exitLabel }}</p>
    <p class="wb-hint line-clamp-2">{{ props.scene.theme }}</p>
    <div class="mt-auto flex flex-wrap gap-1">
      <UiBadge>Depth {{ props.scene.maxDepth }}</UiBadge>
      <UiBadge>Danger: {{ props.scene.dangerLevel }}</UiBadge>
      <UiBadge v-if="props.scene.maxNpcs !== null">Max NPCs: {{ props.scene.maxNpcs }}</UiBadge>
      <UiBadge v-if="props.scene.audioMode">Music: {{ props.scene.audioMode }}</UiBadge>
    </div>
  </div>
</template>
