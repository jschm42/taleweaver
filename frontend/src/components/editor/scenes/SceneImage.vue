<script setup lang="ts">
/** A scene's picture: the thumbnail, else the original, else an icon. */
import { computed, ref, watch } from 'vue'
import { Image } from 'lucide-vue-next'
import { getImageUrl, getOriginalImageUrl, hasRenderableImagePath } from '@/utils/game_icons'

const props = defineProps<{
  path?: string | null
  /** Changes when images were redrawn, so a failed one is tried again. */
  version: number
}>()

const attempt = ref<'thumbnail' | 'original' | 'none'>('thumbnail')
watch(() => [props.path, props.version], () => (attempt.value = 'thumbnail'))

const src = computed(() => {
  if (attempt.value === 'none' || !hasRenderableImagePath(props.path)) return ''
  return attempt.value === 'original' ? getOriginalImageUrl(props.path) : getImageUrl(props.path, { thumbnail: true })
})

function onError(): void {
  const original = getOriginalImageUrl(props.path)
  attempt.value = attempt.value === 'thumbnail' && original && original !== src.value ? 'original' : 'none'
}
</script>

<template>
  <img v-if="src" :src="src" alt="" loading="lazy" class="h-full w-full object-cover" @error="onError" />
  <span v-else class="flex h-full w-full items-center justify-center"><Image class="h-1/4 max-h-10 min-h-4 w-auto text-wb-faint" aria-hidden="true" /></span>
</template>
