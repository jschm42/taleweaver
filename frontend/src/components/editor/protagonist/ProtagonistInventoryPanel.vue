<script setup lang="ts">
import { computed } from 'vue'
import { Backpack, Hammer, Plus, Trash2 } from 'lucide-vue-next'
import ItemAssignPicker from '@/components/editor/items/ItemAssignPicker.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import type { ItemHolder } from '@/components/editor/items/itemHolders'
import type { CreateItemTarget, ReferenceOption } from './protagonistTypes'

/** Items carried at the start (item ids; part of a draft). Empty rows are dropped on save. */
const items = defineModel<string[]>({ required: true })

const props = withDefaults(defineProps<{
  referenceOptions: ReferenceOption[]
  /** The character (or library kit) these items belong to. */
  holder: ItemHolder
  /** Everything the holder carries or wears in the draft. */
  assignedIds: string[]
  canCreate?: boolean
  hint?: string
}>(), {
  canCreate: true,
  hint: 'Items in the backpack at the start.',
})
const emit = defineEmits<{ 'create-new-item': [target: CreateItemTarget] }>()

const objectOptions = computed(() => props.referenceOptions.filter((opt) => opt.type === 'OBJECT'))

function updateItem(index: number, itemId: string): void {
  const next = [...items.value]
  next[index] = itemId
  items.value = next
}

function removeItem(index: number): void {
  items.value = items.value.filter((_, i) => i !== index)
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="wb-hint">{{ props.hint }}</p>
      <div class="flex gap-2">
        <UiButton size="sm" :icon="Plus" @click="items = [...items, '']">Select item</UiButton>
        <UiButton v-if="props.canCreate" size="sm" :icon="Hammer" @click="emit('create-new-item', { type: 'inventory' })">Create new</UiButton>
      </div>
    </div>

    <UiEmptyState
      v-if="items.length === 0"
      :icon="Backpack"
      title="The backpack is empty"
      description="Select an existing item or create a new one."
    />

    <ul v-else class="space-y-2">
      <li v-for="(itemId, index) in items" :key="index" class="flex items-center gap-2">
        <span class="wb-hint w-6 shrink-0 tabular-nums">{{ index + 1 }}</span>
        <div class="min-w-0 flex-grow">
          <ItemAssignPicker
            :model-value="itemId"
            :options="objectOptions"
            :target="props.holder"
            :assigned-ids="props.assignedIds"
            @update:model-value="updateItem(index, $event)"
          />
        </div>
        <UiIconButton
          v-if="props.canCreate"
          :icon="Hammer"
          label="Create a new item for this entry"
          size="sm"
          @click="emit('create-new-item', { type: 'inventory', index })"
        />
        <UiIconButton :icon="Trash2" label="Remove from inventory" variant="danger" size="sm" @click="removeItem(index)" />
      </li>
    </ul>
  </div>
</template>
