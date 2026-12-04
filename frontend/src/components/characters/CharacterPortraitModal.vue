<script setup lang="ts">
/**
 * Draws a library character's portrait: an image style from the catalog (or any description)
 * and an optional prompt of the player's own. The last style used is preselected.
 */
import { ref, watch } from 'vue'
import { ImagePlus } from 'lucide-vue-next'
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
}>()

const emit = defineEmits<{ draw: [request: PortraitRequest] }>()

const style = ref('')
const prompt = ref('')
const advanced = ref(false)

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
        <UiCombobox v-model="style" :options="props.styleOptions" placeholder="e.g. Oil painting" />
      </UiField>
      <UiField label="Prompt" hint="Leave empty to describe the character from the sheet.">
        <UiTextarea v-model="prompt" :rows="4" auto-grow placeholder="Name, role and appearance are used by default." />
      </UiField>
      <UiToggle v-model="advanced" label="Advanced image model" description="Better detail; slower and more expensive." />
    </div>
    <template #footer>
      <UiButton :disabled="props.drawing" @click="open = false">Cancel</UiButton>
      <UiButton variant="ai" :icon="ImagePlus" :loading="props.drawing" @click="draw">Draw portrait</UiButton>
    </template>
  </UiModal>
</template>
