<script setup lang="ts">
import { onBeforeUnmount, watch } from 'vue'
import GeneratorLightbox from '@/components/game/generator/GeneratorLightbox.vue'

/** An image in full size above the editor; a click or Esc closes it. */
const props = defineProps<{
  imageUrl: string | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
}>()

function onKeydown(event: KeyboardEvent): void {
  if (event.key !== 'Escape') return
  event.stopPropagation()
  emit('close')
}

watch(
  () => props.imageUrl,
  (url) => {
    window.removeEventListener('keydown', onKeydown, true)
    if (url) window.addEventListener('keydown', onKeydown, true)
  },
  { immediate: true },
)

onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown, true))
</script>

<template>
  <!-- Teleported with its own stacking layer so it renders above the z-[200] editor modals -->
  <Teleport to="body">
    <div v-if="imageUrl" class="relative z-[300]">
      <GeneratorLightbox :image-url="imageUrl" @close="emit('close')" />
    </div>
  </Teleport>
</template>
