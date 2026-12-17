<script setup lang="ts">
import { computed } from 'vue'
import { Hammer } from 'lucide-vue-next'
import ItemAssignPicker from '@/components/editor/items/ItemAssignPicker.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import { EQUIPMENT_SLOTS } from './heroes/heroCast'
import type { ItemHolder } from '@/components/editor/items/itemHolders'
import type { CreateItemTarget, ReferenceOption } from './protagonistTypes'

/** Items worn at the start, one per slot (slot -> item id; part of a draft). */
const equipment = defineModel<Record<string, string>>({ required: true })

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
  hint: 'Items the character starts with equipped.',
})
const emit = defineEmits<{ 'create-new-item': [target: CreateItemTarget] }>()

const objectOptions = computed(() => props.referenceOptions.filter((opt) => opt.type === 'OBJECT'))

function setSlot(slotKey: string, itemId: string): void {
  const next = { ...equipment.value }
  if (itemId) next[slotKey] = itemId
  else delete next[slotKey]
  equipment.value = next
}
</script>

<template>
  <div class="space-y-4">
    <p class="wb-hint">{{ props.hint }}</p>
    <div class="grid grid-cols-1 gap-x-6 gap-y-4 md:grid-cols-2">
      <UiField v-for="slot in EQUIPMENT_SLOTS" :key="slot.key" :label="slot.label">
        <div class="flex items-center gap-2">
          <div class="min-w-0 flex-grow">
            <ItemAssignPicker
              :model-value="equipment[slot.key] ?? ''"
              :options="objectOptions"
              :target="props.holder"
              :assigned-ids="props.assignedIds"
              placeholder="Empty slot"
              @update:model-value="setSlot(slot.key, $event)"
            />
          </div>
          <UiIconButton
            v-if="props.canCreate"
            :icon="Hammer"
            label="Create a new item for this slot"
            size="sm"
            @click="emit('create-new-item', { type: 'equipment', key: slot.key })"
          />
        </div>
      </UiField>
    </div>
  </div>
</template>
