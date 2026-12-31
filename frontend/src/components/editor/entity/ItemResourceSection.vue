<script setup lang="ts">
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import {
  DEFAULT_RESOURCE_LABEL,
  MAX_RESOURCE_CAP,
  RESOURCE_EMPTY_MSG_MAX_LEN,
  RESOURCE_LABEL_MAX_LEN,
} from '@/composables/editor/useItemResourceForm'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

/** Optional consumable resource (charges, ammo, fuel, durability) settings for an item. */
const ef = useEntityFormContext()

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
      description="Track finite uses per item. Multi-use consumables stay in the backpack until empty; attacks and switch activations spend from this pool."
      @update:model-value="ef.setResourceEnabled"
    />

    <div v-if="ef.resourceEnabled" class="space-y-4 rounded-xl border border-wb-line p-4">
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <UiField label="Label" hint="e.g. Charges, Fuel, Bolts, Durability">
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
