<script setup lang="ts">
/**
 * "Furnish region": writes decorations for every scene of the region that has none yet, one
 * scene after the other. Furnished scenes are never changed; objects come from the scene page.
 */
import { computed, onBeforeUnmount, ref } from 'vue'
import { Sparkles } from 'lucide-vue-next'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { entityService } from '@/services/entityService'
import { bareScenes } from '@/components/editor/scenes/sceneFurnishing'
import UiButton from '@/components/ui/UiButton.vue'

const props = defineProps<{
  adventureId: string
  scenes: { id: string; label: string; decorations: string[] }[]
}>()

const emit = defineEmits<{ (e: 'refresh'): void }>()

const confirm = useConfirm()
const toast = useToast()
const done = ref(0)
const total = ref(0)
const stopped = ref(false)
const running = computed(() => total.value > 0)
const bare = computed(() => bareScenes(props.scenes))

/** False when the model had nothing to suggest or the request failed. */
async function furnish(sceneId: string): Promise<boolean> {
  try {
    const { decorations } = await entityService.furnishScene(props.adventureId, sceneId, false)
    if (!decorations.length) return false
    await entityService.saveEntityText(props.adventureId, {
      target_type: 'scene',
      target_id: sceneId,
      decorative_objects: decorations,
    })
    return true
  } catch {
    return false
  }
}

async function run(): Promise<void> {
  const queue = [...bare.value]
  const ok = await confirm({
    title: 'Furnish this region?',
    message: `The World-Builder writes decorations for ${queue.length} scene(s) without any. You can edit them on each scene's page.`,
    confirmLabel: 'Furnish',
  })
  if (!ok) return
  stopped.value = false
  done.value = 0
  total.value = queue.length
  const failed: string[] = []
  for (const scene of queue) {
    if (stopped.value) break
    if (!(await furnish(scene.id))) failed.push(scene.label)
    done.value += 1
  }
  const furnished = done.value - failed.length
  total.value = 0
  if (furnished) toast.success(`Furnished ${furnished} scene(s).`)
  if (failed.length) toast.error(`No decorations written for: ${failed.join(', ')}.`)
  emit('refresh')
}

// Leaving the page or choosing another region stops after the current scene.
onBeforeUnmount(() => {
  stopped.value = true
})
</script>

<template>
  <div class="flex flex-wrap items-center gap-3">
    <UiButton variant="ai" :icon="Sparkles" :loading="running" :disabled="!bare.length" @click="run">
      {{ running ? `Furnishing ${Math.min(done + 1, total)} of ${total}` : 'Furnish region' }}
    </UiButton>
    <UiButton v-if="running" :disabled="stopped" @click="stopped = true">Stop</UiButton>
    <p class="wb-hint">
      {{ bare.length ? `${bare.length} of ${scenes.length} scene(s) have no decorations yet.` : 'Every scene has decorations.' }}
    </p>
  </div>
</template>
