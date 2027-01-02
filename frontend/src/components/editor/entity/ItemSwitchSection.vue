<script setup lang="ts">
import { computed } from 'vue'
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import ItemSwitchFields from '@/components/editor/entity/ItemSwitchFields.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

/** Switch tab: always on for switch items, optional for every other item type. */
const ef = useEntityFormContext()
const isSwitchType = computed(() => ['SWITCH', 'CONTAINER_SWITCH'].includes(ef.currentItemType))
</script>

<template>
  <div class="space-y-6">
    <UiToggle
      v-if="!isSwitchType"
      :model-value="ef.switchEnabled"
      label="Switch states"
      description="Allow this item to be switched between states (e.g. locked/unlocked, lit/unlit, on/off)."
      @update:model-value="ef.setSwitchEnabled"
    />
    <ItemSwitchFields v-if="isSwitchType || ef.switchEnabled" />
  </div>
</template>
