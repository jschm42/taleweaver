<script setup lang="ts">
import { ref, watch } from 'vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import { showToast } from '@/composables/useToast'
import ModelSetPicker, { type ModelSetChoice } from './ModelSetPicker.vue'
import { applyModelSet, suggestImages } from './applyModelSet'

/** Admin: replace the models of all passes (and images) with a suggested set. */
const open = defineModel<boolean>('open', { required: true })

const choice = ref<ModelSetChoice>('')
const images = ref(suggestImages())
const isSaving = ref(false)
const error = ref('')

watch(open, () => {
  choice.value = ''
  images.value = suggestImages()
  error.value = ''
})

async function apply(): Promise<void> {
  if (!choice.value || choice.value === 'keep') return
  isSaving.value = true
  error.value = ''
  try {
    showToast(await applyModelSet(choice.value, images.value), { tone: 'success' })
    open.value = false
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'The models could not be saved.'
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <UiModal
    v-model:open="open"
    title="Suggested models"
    description="Replaces the models of all text passes, including the Play-Agent and the memory. Everything else stays as it is."
    size="lg"
  >
    <ModelSetPicker v-model:choice="choice" v-model:images="images" />
    <UiNotice v-if="error" tone="danger" class="mt-4">{{ error }}</UiNotice>
    <template #footer>
      <UiButton class="max-sm:min-h-10" @click="open = false">Cancel</UiButton>
      <UiButton variant="primary" class="max-sm:min-h-10" :loading="isSaving" :disabled="!choice" @click="apply">Use these models</UiButton>
    </template>
  </UiModal>
</template>
