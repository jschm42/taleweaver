<script setup lang="ts">
/** Starting-kit extras: items added to the default kit for heroes with a tag. */
import { computed } from 'vue'
import { Plus, Trash2 } from 'lucide-vue-next'
import type { KitExtra } from '@/types/heroes'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiMultiCombobox from '@/components/ui/UiMultiCombobox.vue'

const extras = defineModel<KitExtra[]>({ required: true })

const props = defineProps<{
  /** Item ids of the adventure. */
  itemIds: string[]
}>()

const known = computed(() => new Set(props.itemIds))

function add(): void {
  extras.value.push({ tag: '', inventory: [], equipment: {} })
}

function remove(index: number): void {
  extras.value.splice(index, 1)
}

function setItems(extra: KitExtra, items: string[]): void {
  extra.inventory = items.filter((id) => known.value.has(id))
}
</script>

<template>
  <div class="space-y-3">
    <p v-if="!extras.length" class="wb-hint">No extras: every hero starts with the default kit (the Inventory and Equipment tabs).</p>
    <div
      v-for="(extra, index) in extras"
      :key="index"
      class="grid items-end gap-3 rounded-md border border-wb-line p-3 md:grid-cols-[12rem_1fr_auto]"
    >
      <UiField label="Tag">
        <UiInput v-model="extra.tag" placeholder="e.g. mage" />
      </UiField>
      <UiField label="Extra items">
        <UiMultiCombobox
          :model-value="extra.inventory"
          :options="props.itemIds"
          :allow-custom="false"
          placeholder="Pick items..."
          @update:model-value="setItems(extra, $event)"
        />
      </UiField>
      <UiIconButton :icon="Trash2" label="Remove extra" @click="remove(index)" />
    </div>
    <UiButton size="sm" :icon="Plus" @click="add">Add extra</UiButton>
  </div>
</template>
