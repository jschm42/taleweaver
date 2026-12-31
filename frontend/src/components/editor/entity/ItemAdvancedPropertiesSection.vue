<script setup lang="ts">
import { computed, ref } from 'vue'
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import ItemSwitchFields from '@/components/editor/entity/ItemSwitchFields.vue'
import UiDisclosure from '@/components/ui/UiDisclosure.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

/** Collapsible optional properties for non-switch, non-recipe items. */
const ef = useEntityFormContext()
const open = ref(false)

const isVisible = computed(
  () => ef.type === 'object' && !['SWITCH', 'CONTAINER_SWITCH', 'CONSTRUCTABLE'].includes(ef.currentItemType),
)
const disclosureHint = computed(() =>
  ef.switchEnabled ? `Switch states (${ef.switchStates.length})` : '',
)
</script>

<template>
  <div v-if="isVisible" class="border-t border-wb-line pt-6">
    <UiDisclosure v-model:open="open" label="Advanced properties" :hint="disclosureHint">
      <div class="space-y-6">
        <UiToggle
          :model-value="ef.switchEnabled"
          label="Switch states"
          description="Allow this item to be switched between states (e.g. locked/unlocked, lit/unlit, on/off)."
          @update:model-value="ef.setSwitchEnabled"
        />
        <ItemSwitchFields v-if="ef.switchEnabled" />
      </div>
    </UiDisclosure>
  </div>
</template>
