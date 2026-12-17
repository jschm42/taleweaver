<script setup lang="ts">
import { computed, ref } from 'vue'
import { CopyPlus } from 'lucide-vue-next'
import { useEditor } from '@/composables/editor/editorContext'
import { useItemHolders } from '@/composables/editor/useItemHolders'
import { useToast } from '@/composables/useToast'
import { entityService } from '@/services/entityService'
import EntityReferenceCombobox, { type ReferenceOption } from '@/components/editor/EntityReferenceCombobox.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiModal from '@/components/ui/UiModal.vue'
import { holderNames, holdersLosingItem, isContainerType, isSameHolder, type ItemHolder } from './itemHolders'

/**
 * Picks the item for one inventory row or equipment slot of `target`. Shows who holds each item,
 * asks before taking it from somebody, and can give a copy instead. The assignment is part of
 * the page's draft; only a copy is created at once.
 */
const itemId = defineModel<string>({ required: true })

const props = withDefaults(
  defineProps<{
    options: ReferenceOption[]
    /** Who gets the item. */
    target: ItemHolder
    /** Everything the target holds in the unsaved draft. */
    assignedIds: string[]
    placeholder?: string
  }>(),
  { placeholder: 'Select an item' },
)

const editor = useEditor()
const toast = useToast()
const { holders, unassignedOnly } = useItemHolders()

const pending = ref<ReferenceOption | null>(null)
const isAsking = ref(false)
const isCopying = ref(false)

/** Other holders as saved; the target itself as in the draft. */
function holdersOf(id: string): ItemHolder[] {
  const others = (holders.value.get(id) ?? []).filter((holder) => !isSameHolder(holder, props.target))
  return props.assignedIds.includes(id) ? [props.target, ...others] : others
}

function placeOf(option: ReferenceOption): string | undefined {
  const held = holdersOf(option.id)
  if (held.length) return `held by ${holderNames(held)}`
  return option.sceneLabel ? `in ${option.sceneLabel}` : 'unassigned'
}

const visibleOptions = computed(() =>
  props.options
    .filter((option) => !unassignedOnly.value || option.id === itemId.value || !holdersOf(option.id).length)
    .map((option) => ({ ...option, subtitle: placeOf(option) })),
)

/** A container's copy would list the same contents twice, so containers are only moved. */
function canCopy(option: ReferenceOption): boolean {
  return !isContainerType(option.itemType)
}

const losing = computed(() => (pending.value ? holdersLosingItem(holdersOf(pending.value.id), props.target) : []))

function pick(id: string): void {
  const option = props.options.find((entry) => entry.id === id)
  if (!option || id === itemId.value || !holdersLosingItem(holdersOf(id), props.target).length) {
    itemId.value = id
    return
  }
  pending.value = option
  isAsking.value = true
}

function move(): void {
  if (pending.value) itemId.value = pending.value.id
  isAsking.value = false
}

async function giveCopy(option: ReferenceOption): Promise<void> {
  if (isCopying.value) return
  isCopying.value = true
  try {
    const { new_id } = await entityService.cloneEntity(editor.adventureId, option.id)
    await editor.fetchDebugInfo()
    itemId.value = new_id
    isAsking.value = false
    toast.success(`Copy ${new_id} created. Save to give it to ${props.target.name}.`)
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : 'Failed to copy the item.')
  } finally {
    isCopying.value = false
  }
}
</script>

<template>
  <EntityReferenceCombobox
    :model-value="itemId"
    :options="visibleOptions"
    :placeholder="isCopying ? 'Copying...' : props.placeholder"
    enable-search
    @update:model-value="pick"
  >
    <template #filters>
      <UiCheckbox v-model="unassignedOnly" label="Unassigned only" />
    </template>
    <template #option-action="{ option, close }">
      <UiIconButton
        v-if="canCopy(option)"
        :icon="CopyPlus"
        :label="`Give a copy of ${option.name || option.id}`"
        size="sm"
        :disabled="isCopying"
        @click="close(), giveCopy(option)"
      />
    </template>
  </EntityReferenceCombobox>

  <UiModal v-model:open="isAsking" :title="`Move ${pending?.name || pending?.id}?`" size="sm" alert :persistent="isCopying">
    <p>It is held by {{ holderNames(losing) }}. When you save, it moves to {{ props.target.name }}.</p>
    <p v-if="pending && canCopy(pending)" class="wb-hint mt-2">
      A copy gets its own ID: locks, quests and scripts that name {{ pending.id }} do not accept it.
    </p>
    <template #footer>
      <UiButton :disabled="isCopying" @click="isAsking = false">Cancel</UiButton>
      <UiButton v-if="pending && canCopy(pending)" :icon="CopyPlus" :loading="isCopying" @click="giveCopy(pending)">Give a copy</UiButton>
      <UiButton variant="primary" :disabled="isCopying" data-autofocus @click="move">Move item</UiButton>
    </template>
  </UiModal>
</template>
