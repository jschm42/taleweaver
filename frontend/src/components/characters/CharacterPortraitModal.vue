<script setup lang="ts">
/**
 * Draws a library character's portrait: an image style from the catalog (or any description)
 * and an optional prompt of the player's own, which the AI can write from the sheet or improve.
 * The last style used is preselected.
 */
import { computed, ref, watch } from 'vue'
import { ImagePlus, Wand2 } from 'lucide-vue-next'
import { useToast } from '@/composables/useToast'
import type { PortraitRequest } from '@/types/heroes'
import UiButton from '@/components/ui/UiButton.vue'
import UiCombobox from '@/components/ui/UiCombobox.vue'
import UiField from '@/components/ui/UiField.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

const open = defineModel<boolean>('open', { default: false })

const props = defineProps<{
  name: string
  styleOptions: string[]
  lastStyle: string | null
  drawing: boolean
  /** Writes an image prompt from the sheet (empty input) or improves the given one. */
  suggestPrompt: (prompt: string) => Promise<string>
}>()

const emit = defineEmits<{ draw: [request: PortraitRequest] }>()

const style = ref('')
const prompt = ref('')
const advanced = ref(false)
const suggesting = ref(false)
const toast = useToast()
/** A request runs: the inputs stay as they are until it is done. */
const locked = computed(() => suggesting.value || props.drawing)
const suggestLabel = computed(() => (prompt.value.trim() ? 'Improve prompt' : 'Suggest prompt'))

async function suggest(): Promise<void> {
  suggesting.value = true
  try {
    prompt.value = await props.suggestPrompt(prompt.value.trim())
  } catch (error: unknown) {
    toast.error(error instanceof Error && error.message ? error.message : 'Failed to write the portrait prompt.')
  } finally {
    suggesting.value = false
  }
}

watch(open, (isOpen) => {
  if (!isOpen) return
  style.value = props.lastStyle || ''
  prompt.value = ''
})

function draw(): void {
  emit('draw', {
    image_style: style.value.trim() || undefined,
    prompt: prompt.value.trim() || undefined,
    use_advanced_model: advanced.value,
  })
}
</script>

<template>
  <UiModal v-model:open="open" :title="`Draw a portrait of ${props.name}`" :persistent="props.drawing" size="lg">
    <div class="space-y-4">
      <UiField label="Image style" hint="Pick a style from the catalog or describe one.">
        <UiCombobox v-model="style" :disabled="locked" :options="props.styleOptions" placeholder="e.g. Oil painting" />
      </UiField>
      <UiField label="Prompt" hint="Leave empty to describe the character from the sheet.">
        <UiTextarea v-model="prompt" :disabled="locked" :rows="4" auto-grow placeholder="Name, role and appearance are used by default." />
      </UiField>
      <UiButton size="sm" variant="ai" :icon="Wand2" :loading="suggesting" :disabled="props.drawing" @click="suggest">{{ suggestLabel }}</UiButton>
      <UiToggle v-model="advanced" :disabled="locked" label="Advanced image model" description="Better detail; slower and more expensive." />
    </div>
    <template #footer>
      <UiButton :disabled="props.drawing" @click="open = false">Cancel</UiButton>
      <UiButton variant="ai" :icon="ImagePlus" :loading="props.drawing" :disabled="suggesting" @click="draw">Draw portrait</UiButton>
    </template>
  </UiModal>
</template>
