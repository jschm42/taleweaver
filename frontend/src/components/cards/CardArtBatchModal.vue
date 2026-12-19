<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Sparkles } from 'lucide-vue-next'
import type { DeckArtQuality } from '@/types/cards'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSelect from '@/components/ui/UiSelect.vue'

const open = defineModel<boolean>('open', { default: false })

const props = defineProps<{
  filteredCount: number
  missingCount: number
  styleOptions: string[]
  starting: boolean
}>()

const emit = defineEmits<{
  confirm: [options: { imageStyle: string | null; quality: DeckArtQuality }]
}>()

const selectedStyle = ref('')
const quality = ref<DeckArtQuality>('simple')

const QUALITY_OPTIONS: { value: DeckArtQuality; label: string }[] = [
  { value: 'simple', label: 'Simple model' },
  { value: 'advanced', label: 'Advanced model' },
]

const styleSelectOptions = computed(() => [
  { value: '', label: 'Default (no style override)' },
  ...props.styleOptions.map((style) => ({ value: style, label: style })),
])

watch(open, (isOpen) => {
  if (isOpen && selectedStyle.value && !props.styleOptions.includes(selectedStyle.value)) {
    selectedStyle.value = ''
  }
})

function submit(): void {
  if (props.missingCount === 0 || props.starting) return
  emit('confirm', {
    imageStyle: selectedStyle.value.trim() || null,
    quality: quality.value,
  })
}
</script>

<template>
  <UiModal
    v-model:open="open"
    title="Generate missing card images"
    description="Draws 2:3 illustration-only artwork in the background for cards in the current filter selection that do not have an image yet."
    size="md"
    :persistent="starting"
  >
    <div class="space-y-4">
      <div class="flex items-center gap-2">
        <UiBadge tone="info">
          {{ missingCount }} of {{ filteredCount }} filtered cards missing artwork
        </UiBadge>
      </div>

      <UiField
        label="Image style"
        hint="Uses the server image style catalog; saved cards keep 2:3 illustration-only art."
      >
        <UiSelect
          v-model="selectedStyle"
          :options="styleSelectOptions"
        />
      </UiField>

      <UiField label="Image model">
        <UiSegmented v-model="quality" :options="QUALITY_OPTIONS" label="Image model quality" />
      </UiField>
    </div>

    <template #footer>
      <UiButton variant="ghost" :disabled="starting" @click="open = false">
        Cancel
      </UiButton>
      <UiButton
        variant="ai"
        :icon="Sparkles"
        :disabled="missingCount === 0"
        :loading="starting"
        @click="submit"
      >
        Generate {{ missingCount }} missing {{ missingCount === 1 ? 'image' : 'images' }}
      </UiButton>
    </template>
  </UiModal>
</template>
