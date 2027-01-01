<script setup lang="ts">
/** The scene's spawners with their own save, like the other parts of the scene page (docs/specs/npc_pool.md). */
import { computed, ref, watch } from 'vue'
import { Plus } from 'lucide-vue-next'
import { entityService } from '@/services/entityService'
import { useAssistantDraft } from '@/composables/editor/assistant/assistantPages'
import { useEditor } from '@/composables/editor/editorContext'
import { useToast } from '@/composables/useToast'
import { isUnitsSystem, type TimeForm } from '@/utils/timeSettings'
import type { ReferenceOption } from '@/components/editor/EntityReferenceCombobox.vue'
import UiButton from '@/components/ui/UiButton.vue'
import SpawnerCard from './SpawnerCard.vue'
import { MAX_SPAWNERS, emptySpawner, spawnersForm, spawnersPayload, type SceneSpawner } from './spawnerTypes'

const props = defineProps<{
  adventureId: string
  scene: { id: string | number; spawners?: SceneSpawner[] | null }
  referenceOptions: ReferenceOption[]
}>()
const emit = defineEmits<{ (e: 'refresh'): void }>()

const editor = useEditor()
const toast = useToast()
const draft = ref(spawnersForm(props.scene.spawners))
const isSaving = ref(false)
const isDirty = computed(() => JSON.stringify(draft.value) !== JSON.stringify(spawnersForm(props.scene.spawners)))
const isIncomplete = computed(() => draft.value.some((spawner) => !spawner.npc_id))
const npcOptions = computed(() => props.referenceOptions.filter((option) => String(option.type || '').toUpperCase() === 'NPC'))
const clockOff = computed(() => !editor.form.clock_enabled || isUnitsSystem(editor.form as TimeForm))

watch(() => JSON.stringify(props.scene.spawners), () => {
  draft.value = spawnersForm(props.scene.spawners)
})

useAssistantDraft({
  kind: () => 'scene',
  unsaved: () => (isDirty.value ? { spawners: spawnersPayload(draft.value) } : {}),
  restore: (values) => {
    if ('spawners' in values) draft.value = spawnersForm(values.spawners as SceneSpawner[])
  },
})

async function save(): Promise<void> {
  isSaving.value = true
  try {
    await entityService.saveEntityText(props.adventureId, {
      target_type: 'scene',
      target_id: String(props.scene.id),
      spawners: spawnersPayload(draft.value),
    })
    emit('refresh')
    toast.success('Spawners saved.')
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : 'Failed to save the spawners.')
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <div class="space-y-3 border-t border-wb-line pt-4">
    <div>
      <h4 class="wb-subheading">Spawners</h4>
      <p class="wb-hint">
        Fill this scene with copies of a character without a script, e.g. wolves at night. Mark the character as a
        Pool NPC so that only its copies appear.
      </p>
    </div>
    <SpawnerCard
      v-for="(_, index) in draft"
      :key="index"
      v-model="draft[index]"
      :npc-options="npcOptions"
      :clock-off="clockOff"
      @remove="draft.splice(index, 1)"
    />
    <UiButton size="sm" :icon="Plus" :disabled="draft.length >= MAX_SPAWNERS" @click="draft.push(emptySpawner())">Add spawner</UiButton>
    <div v-if="isDirty" class="flex justify-end gap-2">
      <UiButton size="sm" @click="draft = spawnersForm(scene.spawners)">Revert</UiButton>
      <UiButton size="sm" variant="primary" :disabled="isSaving || isIncomplete" @click="save">Save spawners</UiButton>
    </div>
  </div>
</template>
