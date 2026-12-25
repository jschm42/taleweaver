<script setup lang="ts">
/**
 * "Draw night images": draws the night image for every scene of the region that has a day image
 * but none for the night, one after the other. Existing images are never replaced.
 */
import { computed, onBeforeUnmount, ref } from 'vue'
import { Moon } from 'lucide-vue-next'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { sceneVariantService, type SceneImageVariants } from '@/services/sceneVariantService'
import UiButton from '@/components/ui/UiButton.vue'

const props = defineProps<{
  adventureId: string
  scenes: { id: string; label: string; imageUrl?: string | null; variants?: SceneImageVariants | null }[]
}>()

const emit = defineEmits<{ (e: 'refresh'): void }>()

const confirm = useConfirm()
const toast = useToast()
const done = ref(0)
const total = ref(0)
const stopped = ref(false)
const running = computed(() => total.value > 0)
const missing = computed(() => props.scenes.filter((scene) => scene.imageUrl && !scene.variants?.night))

async function run(): Promise<void> {
  const queue = [...missing.value]
  const ok = await confirm({
    title: 'Draw the night images?',
    message: `The image model draws ${queue.length} image(s), one per scene without a night image. You can stop at any time.`,
    confirmLabel: `Draw ${queue.length} image(s)`,
  })
  if (!ok) return
  stopped.value = false
  done.value = 0
  total.value = queue.length
  let drawn = 0
  let problem = ''
  for (const scene of queue) {
    if (stopped.value) break
    try {
      await sceneVariantService.draw(props.adventureId, scene.id, 'night')
      drawn += 1
    } catch (error: unknown) {
      // A wrong key or an empty balance fails for every scene, so the first problem ends the run.
      problem = `${scene.label}: ${error instanceof Error ? error.message : 'The image could not be drawn.'}`
      break
    }
    done.value += 1
  }
  total.value = 0
  if (drawn) toast.success(`Drew ${drawn} night image(s).`)
  if (problem) toast.error(problem)
  if (drawn) emit('refresh')
}

// Leaving the page or choosing another region stops after the current scene.
onBeforeUnmount(() => {
  stopped.value = true
})
</script>

<template>
  <div class="flex flex-wrap items-center gap-3">
    <UiButton variant="ai" :icon="Moon" :loading="running" :disabled="!missing.length" @click="run">
      {{ running ? `Drawing ${Math.min(done + 1, total)} of ${total}` : 'Draw night images' }}
    </UiButton>
    <UiButton v-if="running" :disabled="stopped" @click="stopped = true">Stop</UiButton>
    <p class="wb-hint">
      {{ missing.length ? `${missing.length} of ${scenes.length} scene(s) have no night image yet.` : 'Every scene with an image has a night image.' }}
    </p>
  </div>
</template>
