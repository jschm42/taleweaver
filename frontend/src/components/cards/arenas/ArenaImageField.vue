<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ImagePlus, Lightbulb, Upload } from 'lucide-vue-next'
import type { ArenaImageSubject } from '@/types/cardArenas'
import type { DeckArtQuality } from '@/types/cards'
import type { SkinId } from '@/skins/skinRegistry'
import type { useCardArtDrafts } from '@/composables/useCardArtDrafts'
import { useToast } from '@/composables/useToast'
import { api } from '@/composables/useApi'
import { cardArenasService } from '@/services/cardArenasService'
import ArtChoiceGrid from '@/components/cards/ArtChoiceGrid.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'

/** The arena's 16:9 background: drawn from a prompt or uploaded, as drafts to choose from. */
const prompt = defineModel<string>('prompt', { required: true })
/** The stored background is dropped when the arena is saved. */
const removed = defineModel<boolean>('removed', { required: true })
const props = defineProps<{
  art: ReturnType<typeof useCardArtDrafts>
  name: string
  design: SkinId
  disabled: boolean
}>()
const emit = defineEmits<{ busy: [busy: boolean] }>()

type Task = 'prompt' | 'draw' | 'upload'

const MAX_PROMPT = 1500
const MAX_UPLOAD_BYTES = 8 * 1024 * 1024
const CURRENT = 'current'
const QUALITY_OPTIONS: { value: DeckArtQuality; label: string }[] = [
  { value: 'simple', label: 'Simple model' },
  { value: 'advanced', label: 'Advanced model' },
]

const toast = useToast()
const quality = ref<DeckArtQuality>('simple')
const imageStyle = ref('')
const styleNames = ref<string[]>([])
const task = ref<Task | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)

const { savedUrl, drafts, selected } = props.art

const styles = computed(() => [
  { value: '', label: 'No style' },
  ...styleNames.value.map((style) => ({ value: style, label: style })),
])
const choices = computed(() => [
  ...(savedUrl.value ? [{ id: CURRENT, url: savedUrl.value, label: 'Current' }] : []),
  ...drafts.value.map((url, index) => ({ id: url, url, label: `Draft ${index + 1}`, removable: true })),
])
const chosen = computed(() => {
  if (removed.value) return null
  return selected.value ?? (savedUrl.value ? CURRENT : null)
})

function subject(): ArenaImageSubject {
  return { name: props.name.trim(), style: props.design, image_prompt: prompt.value.trim() }
}

async function run(kind: Task, action: () => Promise<void>): Promise<void> {
  task.value = kind
  emit('busy', true)
  try {
    await action()
  } catch (err: unknown) {
    toast.error(err instanceof Error && err.message ? err.message : 'The background could not be created.')
  } finally {
    task.value = null
    emit('busy', false)
  }
}

async function addDraft(create: () => Promise<{ image_url: string }>): Promise<void> {
  await props.art.add(create)
  removed.value = false
}

function writePrompt(): Promise<void> {
  return run('prompt', async () => {
    prompt.value = (await cardArenasService.suggestPrompt(subject())).prompt
  })
}

function draw(): Promise<void> {
  const payload = { ...subject(), image_style: imageStyle.value || null, quality: quality.value }
  return run('draw', () => addDraft(() => cardArenasService.drawImage(payload)))
}

async function upload(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (file.size > MAX_UPLOAD_BYTES) {
    toast.error('The background must be an image of at most 8 MB.')
    return
  }
  await run('upload', () => addDraft(() => cardArenasService.uploadImage(file)))
}

function choose(id: string): void {
  removed.value = false
  selected.value = id === CURRENT ? null : id
}

function useNone(): void {
  selected.value = null
  removed.value = true
}

onMounted(async () => {
  try {
    const settings = await api.getSettings({ includeAvailableConstants: false })
    styleNames.value = (settings.image_styles_catalog || [])
      .map((style) => String(style.name || style.id || ''))
      .filter(Boolean)
  } catch {
    // Without the catalog the background is drawn without a style.
    styleNames.value = []
  }
})
</script>

<template>
  <div class="space-y-4">
    <UiField
      label="Image prompt"
      hint="Describe the place. Leave empty to use the arena's name and design."
      :count="prompt.length"
      :max-length="MAX_PROMPT"
    >
      <UiTextarea
        v-model="prompt"
        :rows="3"
        :maxlength="MAX_PROMPT"
        :disabled="disabled"
        placeholder="e.g. A moonlit harbor square between rotting ships, wet cobblestones"
      />
    </UiField>
    <UiButton size="sm" variant="ai" :icon="Lightbulb" :loading="task === 'prompt'" :disabled="disabled" @click="writePrompt">
      {{ prompt.trim() ? 'Improve prompt' : 'Suggest prompt' }}
    </UiButton>

    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
      <UiField label="Image style">
        <UiSelect v-model="imageStyle" :options="styles" :disabled="disabled" />
      </UiField>
      <div class="space-y-1.5">
        <div class="wb-label">Image model</div>
        <UiSegmented v-model="quality" :options="QUALITY_OPTIONS" label="Image model" :disabled="disabled" />
      </div>
    </div>

    <div class="flex flex-wrap items-center gap-3">
      <UiButton variant="ai" :icon="ImagePlus" :loading="task === 'draw'" :disabled="disabled" @click="draw">
        Generate image
      </UiButton>
      <UiButton :icon="Upload" :loading="task === 'upload'" :disabled="disabled" @click="fileInput?.click()">
        Upload image
      </UiButton>
      <input
        ref="fileInput"
        type="file"
        accept="image/png,image/jpeg,image/webp"
        class="hidden"
        aria-label="Background image file"
        @change="upload"
      />
      <span v-if="task === 'draw'" class="wb-hint" role="status">Drawing, this can take a minute...</span>
      <span v-else class="wb-hint">Uploads are cropped to 16:9 around the center (PNG, JPEG or WEBP, at most 8 MB).</span>
    </div>

    <div v-if="choices.length > 0" class="space-y-2 border-t border-wb-line pt-4">
      <p class="wb-hint">The chosen image is kept when you save the arena, the other drafts are deleted.</p>
      <ArtChoiceGrid
        wide
        :choices="choices"
        :selected="chosen"
        :disabled="disabled"
        @select="choose"
        @remove="art.remove"
      />
      <UiButton v-if="chosen" size="sm" variant="ghost" :disabled="disabled" @click="useNone">
        Use no background image
      </UiButton>
      <p v-else class="wb-hint">No background image: the arena shows the floor of its design.</p>
    </div>
  </div>
</template>
