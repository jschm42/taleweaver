<script setup lang="ts">
import { computed, ref } from 'vue'
import { ImagePlus, Lightbulb, Upload } from 'lucide-vue-next'
import type { DeckArtQuality, DeckCoverSubject } from '@/types/cards'
import { cardsService } from '@/services/cardsService'
import type { useCardArtDrafts } from '@/composables/useCardArtDrafts'
import { useToast } from '@/composables/useToast'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'

/** Creates own cover images as drafts: drawn from a prompt, or uploaded and cropped to 2:3. */
const props = defineProps<{
  art: ReturnType<typeof useCardArtDrafts>
  name: string
  description: string
  cardNames: string[]
  imageStyle: string | null
}>()

const emit = defineEmits<{ added: [url: string] }>()

const MAX_PROMPT = 1500
const MAX_CARD_NAMES = 8
const MAX_UPLOAD_BYTES = 8 * 1024 * 1024
const QUALITY_OPTIONS: { value: DeckArtQuality; label: string }[] = [
  { value: 'simple', label: 'Simple model' },
  { value: 'advanced', label: 'Advanced model' },
]

const toast = useToast()
const imagePrompt = ref('')
const quality = ref<DeckArtQuality>('simple')
const busy = ref<'prompt' | 'draw' | 'upload' | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)

const styleNote = computed(() =>
  props.imageStyle
    ? `Drawn in the deck's image style "${props.imageStyle}".`
    : 'No image style is set. Choose one under "Card artwork".',
)

function subject(): DeckCoverSubject {
  return {
    name: props.name.trim(),
    description: props.description.trim(),
    card_names: props.cardNames.slice(0, MAX_CARD_NAMES),
    image_prompt: imagePrompt.value.trim(),
  }
}

async function run(kind: 'prompt' | 'draw' | 'upload', action: () => Promise<void>): Promise<void> {
  busy.value = kind
  try {
    await action()
  } catch (err: unknown) {
    toast.error(err instanceof Error && err.message ? err.message : 'The cover could not be created.')
  } finally {
    busy.value = null
  }
}

const writePrompt = () =>
  run('prompt', async () => {
    imagePrompt.value = (await cardsService.suggestDeckCoverPrompt(subject())).prompt
  })

const draw = () =>
  run('draw', async () => {
    const payload = { ...subject(), image_style: props.imageStyle, quality: quality.value }
    emit('added', await props.art.add(() => cardsService.drawDeckCover(payload)))
  })

async function upload(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (file.size > MAX_UPLOAD_BYTES) {
    toast.error('The cover must be an image of at most 8 MB.')
    return
  }
  await run('upload', async () => {
    emit('added', await props.art.add(() => cardsService.uploadDeckCover(file)))
  })
}
</script>

<template>
  <div class="space-y-4">
    <UiField
      label="Image prompt"
      hint="Leave empty to use the deck's name, description and cards."
      :count="imagePrompt.length"
      :max-length="MAX_PROMPT"
    >
      <UiTextarea
        v-model="imagePrompt"
        :rows="3"
        :maxlength="MAX_PROMPT"
        :disabled="busy !== null"
        placeholder="e.g. A burning lighthouse above a stormy harbor"
      />
    </UiField>
    <UiButton size="sm" variant="ai" :icon="Lightbulb" :loading="busy === 'prompt'" :disabled="busy !== null" @click="writePrompt">
      {{ imagePrompt.trim() ? 'Improve prompt' : 'Write prompt from deck' }}
    </UiButton>

    <div class="space-y-1.5">
      <div class="wb-label">Image model</div>
      <UiSegmented v-model="quality" :options="QUALITY_OPTIONS" label="Image model" :disabled="busy !== null" />
      <p class="wb-hint">{{ styleNote }}</p>
    </div>

    <div class="flex flex-wrap items-center gap-3">
      <UiButton variant="ai" :icon="ImagePlus" :loading="busy === 'draw'" :disabled="busy !== null" @click="draw">
        Generate image
      </UiButton>
      <UiButton variant="secondary" :icon="Upload" :loading="busy === 'upload'" :disabled="busy !== null" @click="fileInput?.click()">
        Upload image
      </UiButton>
      <input ref="fileInput" type="file" accept="image/png,image/jpeg,image/webp" class="hidden" aria-label="Cover image file" @change="upload" />
      <span v-if="busy === 'draw'" class="wb-hint" role="status">Drawing, this can take a minute...</span>
      <span v-else class="wb-hint">Uploads are cropped to 2:3 around the center (PNG, JPEG or WEBP, at most 8 MB).</span>
    </div>
  </div>
</template>
