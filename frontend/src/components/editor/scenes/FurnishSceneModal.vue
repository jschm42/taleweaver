<script setup lang="ts">
/**
 * Reviews the World-Builder's furnishing of one scene: everything is preselected, the author
 * unchecks what does not fit. Nothing is stored before "Add".
 */
import { computed, ref, watch } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { useToast } from '@/composables/useToast'
import { entityService, type SuggestedObject } from '@/services/entityService'
import { mergeDecorations } from '@/components/editor/scenes/sceneFurnishing'
import { generateEditorId, itemTypePrefix } from '@/utils/editor_utils'
import UiButton from '@/components/ui/UiButton.vue'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'

interface Choice<T> {
  value: T
  checked: boolean
}

const open = defineModel<boolean>('open', { default: false })

const props = defineProps<{
  adventureId: string
  sceneId: string
  decorations: string[]
  takenIds: string[]
}>()

const emit = defineEmits<{ (e: 'applied'): void }>()

const toast = useToast()
const loading = ref(false)
const applying = ref(false)
const failure = ref('')
const decorationChoices = ref<Choice<string>[]>([])
const objectChoices = ref<Choice<SuggestedObject>[]>([])
/** Answers to an earlier request (closed or suggested again meanwhile) are dropped. */
let requestId = 0

const chosenCount = computed(
  () => [...decorationChoices.value, ...objectChoices.value].filter((choice) => choice.checked).length,
)
const isEmpty = computed(() => !decorationChoices.value.length && !objectChoices.value.length)

async function suggest(): Promise<void> {
  requestId += 1
  const current = requestId
  failure.value = ''
  decorationChoices.value = []
  objectChoices.value = []
  loading.value = true
  try {
    const result = await entityService.furnishScene(props.adventureId, props.sceneId, true)
    if (current !== requestId) return
    decorationChoices.value = result.decorations.map((value) => ({ value, checked: true }))
    objectChoices.value = result.objects.map((value) => ({ value, checked: true }))
  } catch (error: unknown) {
    if (current !== requestId) return
    failure.value = error instanceof Error ? error.message : 'Failed to furnish the scene.'
  } finally {
    if (current === requestId) loading.value = false
  }
}

watch(open, (isOpen) => {
  if (isOpen) void suggest()
  else requestId += 1
})

function objectHint(item: SuggestedObject): string {
  if (item.item_type === 'CONTAINER') return `Container. ${item.description}`
  return `${item.is_portable ? 'Can be taken' : 'Fixed in place'}. ${item.description}`
}

async function addDecorations(): Promise<void> {
  const chosen = decorationChoices.value.filter((choice) => choice.checked)
  if (!chosen.length) return
  await entityService.saveEntityText(props.adventureId, {
    target_type: 'scene',
    target_id: props.sceneId,
    decorative_objects: mergeDecorations(props.decorations, chosen.map((choice) => choice.value)),
  })
  decorationChoices.value = decorationChoices.value.filter((choice) => !choice.checked)
}

/** One by one, dropping each added object, so a retry after an error adds nothing twice. */
async function addObjects(): Promise<void> {
  const taken = new Set(props.takenIds)
  for (const choice of objectChoices.value.filter((entry) => entry.checked)) {
    const item = choice.value
    const id = generateEditorId({ prefix: itemTypePrefix(item.item_type), sourceName: item.name, takenIds: taken })
    taken.add(id)
    await entityService.createEntity(props.adventureId, {
      entity_id: id,
      entity_type: 'OBJECT',
      scene_id: props.sceneId,
      ...item,
    })
    objectChoices.value = objectChoices.value.filter((entry) => entry !== choice)
  }
}

async function apply(): Promise<void> {
  const count = chosenCount.value
  failure.value = ''
  applying.value = true
  try {
    await addDecorations()
    await addObjects()
    toast.success(`Added ${count} ${count === 1 ? 'entry' : 'entries'} to the scene.`)
    open.value = false
  } catch (error: unknown) {
    failure.value = error instanceof Error ? error.message : 'Failed to add the furnishing.'
  } finally {
    applying.value = false
    // Also after an error: a part may already be stored.
    emit('applied')
  }
}
</script>

<template>
  <UiModal
    v-model:open="open"
    title="Furnish room"
    description="The World-Builder suggests what could stand in this scene. Uncheck what does not fit."
    size="lg"
    :persistent="applying"
  >
    <div class="max-h-96 space-y-6 overflow-y-auto pr-1">
      <div v-if="loading" class="flex items-center justify-center gap-3 py-10">
        <UiSpinner />
        <p class="wb-hint">Looking around the scene...</p>
      </div>
      <UiNotice v-if="failure" tone="danger">{{ failure }}</UiNotice>
      <UiEmptyState
        v-if="!loading && !failure && isEmpty"
        title="No suggestions"
        description="The World-Builder found nothing to add to this scene."
      />

      <div v-if="decorationChoices.length" class="space-y-2">
        <p class="wb-subheading">Decorations</p>
        <p class="wb-hint">Narrated, but not usable.</p>
        <div class="grid gap-2 sm:grid-cols-2">
          <UiCheckbox v-for="choice in decorationChoices" :key="choice.value" v-model="choice.checked" :label="choice.value" />
        </div>
      </div>

      <div v-if="objectChoices.length" class="space-y-2">
        <p class="wb-subheading">Objects</p>
        <p class="wb-hint">Usable by the player and added to this scene; containers start empty.</p>
        <UiCheckbox
          v-for="choice in objectChoices"
          :key="choice.value.name"
          v-model="choice.checked"
          :label="choice.value.name"
          :description="objectHint(choice.value)"
        />
      </div>
    </div>
    <template #footer>
      <UiButton variant="ai" :icon="RefreshCw" :disabled="loading || applying" @click="suggest">Suggest again</UiButton>
      <UiButton :disabled="applying" @click="open = false">Cancel</UiButton>
      <UiButton variant="primary" :loading="applying" :disabled="!chosenCount || loading" @click="apply">
        Add {{ chosenCount || '' }}
      </UiButton>
    </template>
  </UiModal>
</template>
