<script setup lang="ts">
/**
 * SceneBackdrop — full-screen artwork of the current scene.
 *
 * A new image in the same scene (nightfall, a script) cross-fades once it has loaded; a scene
 * change swaps it at once, because the scene transition covers that.
 */
import { onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps<{ src: string; sceneId?: string | null }>()
const emit = defineEmits<{ (e: 'error'): void }>()

const shown = ref(props.src)
const fades = ref(false)
let pending: HTMLImageElement | null = null

function cancelPending(): void {
  if (!pending) return
  pending.onload = null
  pending.onerror = null
  pending = null
}

function show(src: string, fade: boolean): void {
  cancelPending()
  fades.value = fade
  shown.value = src
}

function fadeTo(src: string): void {
  cancelPending()
  pending = new Image()
  pending.onload = () => show(src, true)
  pending.onerror = () => {
    cancelPending()
    emit('error')
  }
  pending.src = src
}

watch(
  () => [props.src, props.sceneId] as const,
  ([src, sceneId], [, previousScene]) => {
    if (sceneId !== previousScene) show(src, false)
    else if (src === shown.value) cancelPending()
    else fadeTo(src)
  },
)
onBeforeUnmount(cancelPending)
</script>

<template>
  <Transition name="scene-fade" :css="fades">
    <img
      :key="shown"
      :src="shown"
      class="tw-scene-image absolute inset-0 w-full h-full object-cover object-center scale-[1.01]"
      alt="Scene background"
      @error="emit('error')"
    />
  </Transition>
</template>

<style scoped>
/* The new image fades in above the old one, which stays opaque so nothing shines through. */
.scene-fade-enter-active {
  z-index: 1;
  transition: opacity 2s ease;
}

.scene-fade-enter-from {
  opacity: 0;
}

.scene-fade-leave-active {
  transition: visibility 0s linear 2s;
}

.scene-fade-leave-to {
  visibility: hidden;
}

@media (prefers-reduced-motion: reduce) {
  .scene-fade-enter-active {
    transition-duration: 0.01s;
  }

  .scene-fade-leave-active {
    transition-delay: 0.01s;
  }
}
</style>
