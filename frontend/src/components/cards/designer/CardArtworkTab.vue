<script setup lang="ts">
import { computed, ref } from 'vue'
import { ImagePlus, Lightbulb } from 'lucide-vue-next'
import type { CardArtSubject, DeckArtQuality } from '@/types/cards'
import type { CardFormState } from '@/utils/cardDesignerForm'
import { cardsService } from '@/services/cardsService'
import { useToast } from '@/composables/useToast'
import type { useCardArtDrafts } from '@/composables/useCardArtDrafts'
import ArtChoiceGrid from '@/components/cards/ArtChoiceGrid.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'

/** Artwork generator: prompt (with AI help), style, model, and the drafts to choose from. */
const form = defineModel<CardFormState>('form', { required: true })

const props = defineProps<{
  art: ReturnType<typeof useCardArtDrafts>
  styleOptions: string[]
  disabled: boolean
}>()

const emit = defineEmits<{ busy: [busy: boolean] }>()

const MAX_PROMPT = 1500
const CURRENT = 'current'
const QUALITY_OPTIONS: { value: DeckArtQuality; label: string }[] = [
  { value: 'simple', label: 'Simple model' },
  { value: 'advanced', label: 'Advanced model' },
]

const toast = useToast()
const quality = ref<DeckArtQuality>('simple')
const writing = ref(false)

const styles = computed(() => [
  { value: '', label: 'No style' },
  ...props.styleOptions.map((style) => ({ value: style, label: style })),
])

const { savedUrl, drafts, selected, drawing } = props.art

const hasSubject = computed(() => Boolean(form.value.name.trim() || form.value.image_prompt.trim()))
const locked = computed(() => props.disabled || writing.value || drawing.value)

/** The stored artwork first (selected null = keep it), then the drafts in drawing order. */
const choices = computed(() => [
  ...(savedUrl.value ? [{ id: CURRENT, url: savedUrl.value, label: 'Current' }] : []),
  ...drafts.value.map((url, index) => ({ id: url, url, label: `Draft ${index + 1}`, removable: true })),
])

function subject(): CardArtSubject {
  return {
    name: form.value.name.trim(),
    kind: form.value.kind,
    keywords: form.value.keywords,
    flavor: form.value.flavor,
    image_prompt: form.value.image_prompt.trim(),
  }
}

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback
}

async function writePrompt(): Promise<void> {
  writing.value = true
  emit('busy', true)
  try {
    form.value.image_prompt = (await cardsService.suggestCardArtPrompt(subject())).prompt
  } catch (err: unknown) {
    toast.error(errorText(err, 'Failed to write the image prompt.'))
  } finally {
    writing.value = false
    emit('busy', false)
  }
}

async function draw(): Promise<void> {
  try {
    await props.art.draw(subject(), form.value.image_style, quality.value)
  } catch (err: unknown) {
    toast.error(errorText(err, 'Failed to generate artwork.'))
  }
}
</script>

<template>
  <div class="space-y-5">
    <div class="space-y-2">
      <UiField
        label="Image prompt"
        hint="Describe only the scene. Leave empty to use the card's name, keywords and flavor text."
        :count="form.image_prompt.length"
        :max-length="MAX_PROMPT"
      >
        <UiTextarea
          v-model="form.image_prompt"
          :rows="4"
          :maxlength="MAX_PROMPT"
          :disabled="locked"
          placeholder="e.g. A brass lantern held by a cloaked lookout on a foggy pier"
        />
      </UiField>
      <UiButton size="sm" variant="ai" :icon="Lightbulb" :loading="writing" :disabled="locked || !hasSubject" @click="writePrompt">
        {{ form.image_prompt.trim() ? 'Improve prompt' : 'Write prompt from card' }}
      </UiButton>
    </div>

    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
      <UiField label="Style">
        <UiSelect v-model="form.image_style" :options="styles" :disabled="locked" />
      </UiField>
      <div class="space-y-1.5">
        <div class="wb-label">Image model</div>
        <UiSegmented v-model="quality" :options="QUALITY_OPTIONS" label="Image model" :disabled="locked" />
      </div>
    </div>

    <div class="flex flex-wrap items-center gap-3">
      <UiButton variant="ai" :icon="ImagePlus" :loading="drawing" :disabled="locked || !hasSubject" @click="draw">
        {{ choices.length > 0 ? 'Generate another image' : 'Generate image' }}
      </UiButton>
      <span v-if="!hasSubject" class="wb-hint">Enter a card name or an image prompt first.</span>
      <span v-else-if="drawing" class="wb-hint" role="status">Drawing, this can take a minute...</span>
    </div>

    <div v-if="choices.length > 0" class="space-y-2 border-t border-wb-line pt-5">
      <div class="wb-label">Choose the artwork</div>
      <p class="wb-hint">The chosen image is kept when you save the card, the other drafts are deleted.</p>
      <ArtChoiceGrid
        :choices="choices"
        :selected="selected ?? CURRENT"
        :disabled="disabled"
        @select="selected = $event === CURRENT ? null : $event"
        @remove="art.remove"
      />
    </div>
  </div>
</template>
