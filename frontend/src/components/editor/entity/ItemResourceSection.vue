<script setup lang="ts">
import { computed } from 'vue'
import { stackItems, type StackEntity } from '@/components/editor/items/heldStacks'
import EntityReferenceCombobox, { type ReferenceOption } from '@/components/editor/EntityReferenceCombobox.vue'
import { useEditor } from '@/composables/editor/editorContext'
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import {
  DEFAULT_RESOURCE_LABEL,
  MAX_RESOURCE_CAP,
  RESOURCE_EMPTY_MSG_MAX_LEN,
  RESOURCE_LABEL_MAX_LEN,
  type ResourceSource,
} from '@/composables/editor/useItemResourceForm'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

/** Optional consumable resource of an item: a counter of its own, or a stack item it uses up. */
const ef = useEntityFormContext()
const editor = useEditor()

const SOURCES: { value: ResourceSource; label: string }[] = [
  { value: 'counter', label: 'Own counter' },
  { value: 'stack', label: 'Stack item' },
]

const stackOptions = computed(() => {
  const own = String(ef.entityId || '').toUpperCase()
  const stacks = stackItems((editor.debugData?.entities_all ?? []) as StackEntity[])
  const ids = new Set(stacks.map((item) => String(item.id).toUpperCase()).filter((id) => id !== own))
  return (editor.referenceOptions as ReferenceOption[]).filter((option) => ids.has(option.id.toUpperCase()))
})
const stackItem = computed(() =>
  stackOptions.value.find((option) => option.id.toUpperCase() === ef.resourceItemId.toUpperCase()),
)
const stackError = computed(() => {
  if (!ef.resourceItemId) return 'Choose the item that is used up. Without one the resource is not saved.'
  return stackItem.value ? '' : `${ef.resourceItemId} does not exist or has no stack.`
})

function setNumber(setter: (val: number) => void, raw: string | number | null, fallback: number) {
  const parsed = Number(raw)
  setter(Number.isFinite(parsed) ? Math.trunc(parsed) : fallback)
}
</script>

<template>
  <div class="space-y-4">
    <UiToggle
      :model-value="ef.resourceEnabled"
      label="Resource (charges, ammo, fuel, durability)"
      description="Attacks, uses and switching on spend from it. Count charges on the item itself, or use up a stack item such as arrows or oil."
      @update:model-value="ef.setResourceEnabled"
    />

    <div v-if="ef.resourceEnabled" class="space-y-4 rounded-xl border border-wb-line p-4">
      <UiSegmented v-model="ef.resourceSource" :options="SOURCES" label="What is used up" />

      <p v-if="ef.resourceSource === 'stack' && !stackOptions.length && !ef.resourceItemId" class="wb-hint">
        No other item can be stacked yet. Switch it on in the Stack tab of the arrows, the oil or whatever is used up.
      </p>
      <div v-else-if="ef.resourceSource === 'stack'" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <UiField
          label="Stack item"
          hint="Every use takes pieces off the stack the player carries. Its quantity is the only count."
          :error="stackError"
        >
          <EntityReferenceCombobox
            v-model="ef.resourceItemId"
            :options="stackOptions"
            placeholder="Select a stack item"
            enable-search
          />
        </UiField>
        <UiField label="Pieces per use" hint="Spent per action (0 = script only)">
          <UiInput
            type="number"
            :model-value="ef.resourceCostPerUse"
            min="0"
            :max="MAX_RESOURCE_CAP"
            mono
            @update:model-value="(val) => setNumber((n) => (ef.resourceCostPerUse = n), val, 0)"
          />
        </UiField>
        <UiField label="Label" hint="Shown in the game. Empty = the name of the stack item.">
          <UiInput
            :model-value="ef.resourceLabel === DEFAULT_RESOURCE_LABEL ? '' : ef.resourceLabel"
            :maxlength="RESOURCE_LABEL_MAX_LEN"
            :placeholder="stackItem?.name || ''"
            @update:model-value="(val) => (ef.resourceLabel = String(val ?? ''))"
          />
        </UiField>
      </div>

      <div v-else class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <UiField label="Label" hint="e.g. Charges, Fuel, Durability">
          <UiInput
            :model-value="ef.resourceLabel"
            :maxlength="RESOURCE_LABEL_MAX_LEN"
            :placeholder="DEFAULT_RESOURCE_LABEL"
            @update:model-value="(val) => (ef.resourceLabel = String(val ?? ''))"
          />
        </UiField>

        <UiField label="Max" hint="Capacity (1-9999)">
          <UiInput
            type="number"
            :model-value="ef.resourceMax"
            min="1"
            :max="MAX_RESOURCE_CAP"
            mono
            @update:model-value="(val) => setNumber((n) => (ef.resourceMax = n), val, 1)"
          />
        </UiField>

        <UiField label="Initial current" hint="Starting amount">
          <UiInput
            type="number"
            :model-value="ef.resourceCurrent"
            min="0"
            :max="Math.max(1, ef.resourceMax || 1)"
            mono
            @update:model-value="(val) => setNumber((n) => (ef.resourceCurrent = n), val, 0)"
          />
        </UiField>

        <UiField label="Cost per use" hint="Spent per action (0 = script only)">
          <UiInput
            type="number"
            :model-value="ef.resourceCostPerUse"
            min="0"
            :max="Math.max(1, ef.resourceMax || 1)"
            mono
            @update:model-value="(val) => setNumber((n) => (ef.resourceCostPerUse = n), val, 0)"
          />
        </UiField>
      </div>

      <UiField
        label="Empty message"
        hint="Optional message shown when the item has not enough left."
        :count="(ef.resourceEmptyMessage || '').length"
        :max-length="RESOURCE_EMPTY_MSG_MAX_LEN"
      >
        <UiInput
          :model-value="ef.resourceEmptyMessage"
          :maxlength="RESOURCE_EMPTY_MSG_MAX_LEN"
          placeholder="e.g. The lantern sputters out of oil."
          @update:model-value="(val) => (ef.resourceEmptyMessage = String(val ?? ''))"
        />
      </UiField>
    </div>
  </div>
</template>
