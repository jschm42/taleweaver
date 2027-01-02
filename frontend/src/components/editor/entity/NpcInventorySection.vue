<script setup lang="ts">
import { computed } from 'vue'
import { Plus, Trash2 } from 'lucide-vue-next'
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import HeldStacksSection from '@/components/editor/items/HeldStacksSection.vue'
import ItemAssignPicker from '@/components/editor/items/ItemAssignPicker.vue'
import type { ItemHolder } from '@/components/editor/items/itemHolders'
import UiButton from '@/components/ui/UiButton.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiSection from '@/components/ui/UiSection.vue'

const ef = useEntityFormContext()
const holder = computed<ItemHolder>(() => ({ kind: 'npc', id: ef.entityId, name: ef.localForm.name || ef.entityId }))

function removeItem(index: number): void {
  ef.localForm.inventory_input = ef.localForm.inventory_input.filter((_: string, i: number) => i !== index)
}

function addItem(): void {
  ef.localForm.inventory_input = [...(ef.localForm.inventory_input || []), '']
}
</script>

<template>
  <UiSection
    v-if="ef.type === 'npc'"
    title="Inventory"
    description="Items the character carries; dropped as loot when defeated."
  >
    <div class="space-y-2">
      <div v-for="(_item, idx) in ef.localForm.inventory_input" :key="idx" class="flex items-center gap-2">
        <ItemAssignPicker
          v-model="ef.localForm.inventory_input[idx]"
          :options="ef.itemReferenceOptions"
          :target="holder"
          :assigned-ids="ef.localForm.inventory_input"
        />
        <UiIconButton :icon="Trash2" label="Remove item" variant="danger" size="sm" @click="removeItem(idx)" />
      </div>
      <p v-if="!ef.localForm.inventory_input || ef.localForm.inventory_input.length === 0" class="wb-hint">
        No items yet.
      </p>
      <UiButton size="sm" :icon="Plus" @click="addItem">Add item</UiButton>
    </div>
  </UiSection>
  <HeldStacksSection
    v-if="ef.type === 'npc' && !ef.props.isCreateEntityMode"
    :key="ef.entityId"
    class="mt-6 border-t border-wb-line pt-6"
    kind="npc"
    :holder-id="ef.entityId"
  />
</template>
