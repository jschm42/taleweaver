<script setup lang="ts">
import { computed } from 'vue'
import { Plus, Trash2 } from 'lucide-vue-next'
import { entityService } from '@/services/entityService'
import { useAssistantDraft } from '@/composables/editor/assistant/assistantPages'
import { useEditor } from '@/composables/editor/editorContext'
import { MAX_STACK_QUANTITY, toStackCount } from '@/composables/editor/useItemStackForm'
import { useDraft } from '@/composables/useDraft'
import { useToast } from '@/composables/useToast'
import { useEntitySubform } from '@/components/editor/entity/entitySubforms'
import EntityReferenceCombobox, { type ReferenceOption } from '@/components/editor/EntityReferenceCombobox.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSection from '@/components/ui/UiSection.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import { heldStacksPayload, stackItems, stackOf, stacksAt, type HeldStackRow, type StackEntity } from './heldStacks'

/**
 * How much of each stack item lies in a scene, in a container or with a character. In the entity
 * form "Save changes" saves it; on the scene page it has its own button like the other parts there.
 */
const props = defineProps<{ kind: 'scene' | 'npc' | 'object'; holderId: string }>()
const emit = defineEmits<{ (e: 'refresh'): void }>()

const editor = useEditor()
const toast = useToast()

const entities = computed(() => (editor.debugData?.entities_all ?? []) as StackEntity[])
const items = computed(() => stackItems(entities.value))
const { draft, isDirty, isSaving, reset, commit } = useDraft<HeldStackRow[]>(() => stacksAt(props.holderId, entities.value))

const names = computed(() => new Map(items.value.map((item) => [String(item.id), item.name || String(item.id)])))
const unused = computed(() => items.value.filter((item) => !draft.value.some((row) => row.item_id === item.id)))

function optionsFor(row: HeldStackRow): ReferenceOption[] {
  const wanted = new Set([row.item_id, ...unused.value.map((item) => String(item.id))])
  return (editor.referenceOptions as ReferenceOption[]).filter((option) => wanted.has(option.id))
}

/** The pieces an item starts with cannot exceed what the player can carry. */
function limitOf(row: HeldStackRow): number {
  const item = row.startsHere ? items.value.find((entry) => entry.id === row.item_id) : undefined
  return (item && stackOf(item)?.max) || MAX_STACK_QUANTITY
}

function addRow(): void {
  draft.value.push({ item_id: '', quantity: 1, hidden: false, startsHere: false })
}

async function persist(): Promise<void> {
  await commit((rows) =>
    entityService.saveEntityText(editor.adventureId, {
      target_type: props.kind,
      target_id: props.holderId,
      held_stacks: heldStacksPayload(rows),
    }),
  )
}

const embedded = useEntitySubform({
  label: 'Stacks',
  isDirty: () => isDirty.value,
  error: () => null,
  save: persist,
})

if (props.kind === 'scene') {
  useAssistantDraft({
    kind: () => 'scene',
    unsaved: () => (isDirty.value ? { held_stacks: draft.value } : {}),
    restore: (values) => {
      if ('held_stacks' in values) draft.value = values.held_stacks as HeldStackRow[]
    },
  })
}

async function save(): Promise<void> {
  try {
    await persist()
    emit('refresh')
    toast.success('Stacks saved.')
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : 'Failed to save the stacks.')
  }
}
</script>

<template>
  <UiSection title="Stacks" description="How many coins, arrows or potions are here. Picking them up adds to the player's stack.">
    <p v-if="!items.length" class="wb-hint">No item can be stacked yet. Switch it on in the Stack tab of an item.</p>
    <template v-else>
      <div
        v-for="(row, index) in draft"
        :key="index"
        class="flex flex-wrap items-end gap-3 rounded-xl border border-wb-line p-3"
      >
        <div class="w-full min-w-0 sm:w-auto sm:flex-1">
          <p class="wb-label mb-1.5">Item</p>
          <div v-if="row.startsHere" class="min-h-9">
            <p class="wb-body truncate">{{ names.get(row.item_id) }}</p>
            <p class="wb-hint">Starts here</p>
          </div>
          <EntityReferenceCombobox v-else v-model="row.item_id" :options="optionsFor(row)" placeholder="Select an item" enable-search />
        </div>
        <UiField label="Quantity" class="w-28">
          <UiInput
            type="number"
            min="1"
            :max="limitOf(row)"
            mono
            :model-value="row.quantity"
            @update:model-value="(val) => (row.quantity = toStackCount(val, 1, limitOf(row)))"
          />
        </UiField>
        <UiToggle v-if="kind === 'scene' && !row.startsHere" v-model="row.hidden" label="Hidden" class="pb-2" />
        <UiIconButton
          v-if="!row.startsHere"
          class="ml-auto"
          :icon="Trash2"
          label="Remove stack"
          variant="danger"
          @click="draft.splice(index, 1)"
        />
      </div>
      <UiButton size="sm" :icon="Plus" :disabled="!unused.length" @click="addRow">Add stack</UiButton>
    </template>
    <div v-if="isDirty && !embedded" class="flex justify-end gap-2">
      <UiButton size="sm" :disabled="isSaving" @click="reset">Revert</UiButton>
      <UiButton size="sm" variant="primary" :loading="isSaving" @click="save">Save stacks</UiButton>
    </div>
  </UiSection>
</template>
