<script setup lang="ts">
/** The scene's dice checks with their own save, like the other parts of the scene page. */
import { computed, ref, watch } from 'vue'
import { entityService } from '@/services/entityService'
import { useAssistantDraft } from '@/composables/editor/assistant/assistantPages'
import { useToast } from '@/composables/useToast'
import UiButton from '@/components/ui/UiButton.vue'
import AuthoredChecksField from './AuthoredChecksField.vue'
import { checksForm, checksPayload, type StoredCheck } from './checkTypes'

const props = defineProps<{ adventureId: string; scene: { id: string | number; checks?: StoredCheck[] | null } }>()
const emit = defineEmits<{ (e: 'refresh'): void }>()

const toast = useToast()
const draft = ref(checksForm(props.scene.checks))
const isSaving = ref(false)
const isDirty = computed(() => JSON.stringify(draft.value) !== JSON.stringify(checksForm(props.scene.checks)))

watch(() => JSON.stringify(props.scene.checks), () => {
  draft.value = checksForm(props.scene.checks)
})

useAssistantDraft({
  kind: () => 'scene',
  unsaved: () => (isDirty.value ? { checks: checksPayload(draft.value) } : {}),
  restore: (values) => {
    if ('checks' in values) draft.value = checksForm(values.checks as StoredCheck[])
  },
})

async function save(): Promise<void> {
  isSaving.value = true
  try {
    await entityService.saveEntityText(props.adventureId, {
      target_type: 'scene',
      target_id: String(props.scene.id),
      checks: checksPayload(draft.value),
    })
    emit('refresh')
    toast.success('Dice checks saved.')
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : 'Failed to save the dice checks.')
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <div class="space-y-3 border-t border-wb-line pt-4">
    <AuthoredChecksField
      v-model="draft"
      description="Risky things to try in this scene. Never make one the only way forward."
      attempt-placeholder="e.g. Climb the wet cliff"
    />
    <div v-if="isDirty" class="flex justify-end gap-2">
      <UiButton size="sm" @click="draft = checksForm(scene.checks)">Revert</UiButton>
      <UiButton size="sm" variant="primary" :disabled="isSaving" @click="save">Save dice checks</UiButton>
    </div>
  </div>
</template>
