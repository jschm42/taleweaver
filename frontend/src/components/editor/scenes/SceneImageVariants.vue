<script setup lang="ts">
/**
 * A scene's images for dawn, dusk and night. The scene's own image is the day image and shows
 * whenever a time of day has none. Every action saves at once.
 */
import { computed, ref } from 'vue'
import { ImageOff, Sparkles, Trash2, Upload } from 'lucide-vue-next'
import { useEditor } from '@/composables/editor/editorContext'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { sceneVariantService, type SceneImageVariants, type VariantPhase } from '@/services/sceneVariantService'
import { visualService } from '@/services/visualService'
import { isUnitsSystem, type TimeForm } from '@/utils/timeSettings'
import UiButton from '@/components/ui/UiButton.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiNotice from '@/components/ui/UiNotice.vue'

const props = defineProps<{
  adventureId: string
  sceneId: string
  variants?: SceneImageVariants | null
}>()

const emit = defineEmits<{ (e: 'refresh'): void }>()

const PHASES: { id: VariantPhase; label: string }[] = [
  { id: 'dawn', label: 'Dawn' },
  { id: 'dusk', label: 'Dusk' },
  { id: 'night', label: 'Night' },
]

const editor = useEditor()
const confirm = useConfirm()
const toast = useToast()
const busy = ref<VariantPhase | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const uploadPhase = ref<VariantPhase>('night')

const hasVariants = computed(() => PHASES.some((phase) => props.variants?.[phase.id]))
const noTimeOfDay = computed(() => !editor.form.clock_enabled || isUnitsSystem(editor.form as TimeForm))

async function run(phase: VariantPhase, action: () => Promise<SceneImageVariants>): Promise<void> {
  busy.value = phase
  try {
    await action()
    emit('refresh')
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : 'The image could not be changed.')
  } finally {
    busy.value = null
  }
}

async function draw(phase: VariantPhase, label: string): Promise<void> {
  if (props.variants?.[phase]) {
    const ok = await confirm({
      title: `Redraw the ${label.toLowerCase()} image?`,
      message: 'The new image replaces the current one.',
      confirmLabel: 'Redraw',
    })
    if (!ok) return
  }
  await run(phase, () => sceneVariantService.draw(props.adventureId, props.sceneId, phase))
}

function chooseFile(phase: VariantPhase): void {
  uploadPhase.value = phase
  fileInput.value?.click()
}

async function upload(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  const check = visualService.validateFile(file)
  if (!check.valid) {
    toast.error(check.error || 'Unsupported file.')
    return
  }
  const phase = uploadPhase.value
  await run(phase, () => sceneVariantService.upload(props.adventureId, props.sceneId, phase, file))
}

async function remove(phase: VariantPhase, label: string): Promise<void> {
  const ok = await confirm({
    title: `Remove the ${label.toLowerCase()} image?`,
    message: 'The scene shows its day image at this time again.',
    confirmLabel: 'Remove',
    danger: true,
  })
  if (ok) await run(phase, () => sceneVariantService.remove(props.adventureId, props.sceneId, phase))
}
</script>

<template>
  <section class="space-y-3">
    <div>
      <p class="wb-label">Dawn, dusk and night images</p>
      <p class="wb-hint">
        Optional. The scene image is the day image and is also shown at every time without its own.
        Drawing uses the scene's description plus the time of day, one image each.
      </p>
    </div>

    <UiNotice v-if="noTimeOfDay && hasVariants" tone="warn">
      Without the day and time clock only scripts show these images. Switch the clock on under Time.
    </UiNotice>

    <ul class="grid gap-3 sm:grid-cols-3">
      <li v-for="phase in PHASES" :key="phase.id" class="overflow-hidden rounded-md border border-wb-line bg-wb-raised">
        <img
          v-if="variants?.[phase.id]"
          :src="variants[phase.id]"
          :alt="`Scene at ${phase.label.toLowerCase()}`"
          class="aspect-[3/2] w-full object-cover"
        />
        <div v-else class="flex aspect-[3/2] w-full flex-col items-center justify-center gap-1 text-wb-muted">
          <ImageOff class="h-5 w-5" aria-hidden="true" />
          <span class="wb-hint">Uses the day image</span>
        </div>
        <div class="flex flex-wrap items-center gap-1 p-2">
          <span class="wb-body mr-auto">{{ phase.label }}</span>
          <UiButton
            variant="ai"
            size="sm"
            :icon="Sparkles"
            :loading="busy === phase.id"
            :disabled="busy !== null"
            :aria-label="`Draw the ${phase.label.toLowerCase()} image`"
            @click="draw(phase.id, phase.label)"
          >
            {{ variants?.[phase.id] ? 'Redraw' : 'Draw' }}
          </UiButton>
          <UiIconButton
            :icon="Upload"
            size="sm"
            :label="`Upload a ${phase.label.toLowerCase()} image`"
            :disabled="busy !== null"
            @click="chooseFile(phase.id)"
          />
          <UiIconButton
            v-if="variants?.[phase.id]"
            :icon="Trash2"
            size="sm"
            variant="danger"
            :label="`Remove the ${phase.label.toLowerCase()} image`"
            :disabled="busy !== null"
            @click="remove(phase.id, phase.label)"
          />
        </div>
      </li>
    </ul>
    <input ref="fileInput" type="file" accept="image/png,image/jpeg,image/webp" class="hidden" @change="upload" />
  </section>
</template>
