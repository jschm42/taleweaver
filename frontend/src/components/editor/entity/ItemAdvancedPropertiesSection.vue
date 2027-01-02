<script setup lang="ts">
import { computed, ref } from 'vue'
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import ItemActionGuardsSection from '@/components/editor/entity/ItemActionGuardsSection.vue'
import ItemResourceSection from '@/components/editor/entity/ItemResourceSection.vue'
import ItemStackSection from '@/components/editor/entity/ItemStackSection.vue'
import ItemSwitchFields from '@/components/editor/entity/ItemSwitchFields.vue'
import UiDisclosure from '@/components/ui/UiDisclosure.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

/** Collapsible optional properties (quantity, switch states, resources, and action guards) for non-recipe items. */
const ef = useEntityFormContext()
const open = ref(false)

const isVisible = computed(() => ef.type === 'object' && ef.currentItemType !== 'CONSTRUCTABLE')
const showsSwitchToggle = computed(
  () => !['SWITCH', 'CONTAINER_SWITCH'].includes(ef.currentItemType),
)
const disclosureHint = computed(() => {
  const parts: string[] = []
  if (ef.stackSummary) {
    parts.push(`Stack (${ef.stackSummary})`)
  }
  if (showsSwitchToggle.value && ef.switchEnabled) {
    parts.push(`Switch states (${ef.switchStates.length})`)
  }
  if (ef.resourceEnabled && ef.resourceSummary) {
    parts.push(`Resource (${ef.resourceSummary})`)
  }
  if (ef.configuredActionGuardCount > 0) {
    parts.push(`Action guards (${ef.configuredActionGuardCount})`)
  }
  return parts.join(' · ')
})
</script>

<template>
  <div v-if="isVisible" class="border-t border-wb-line pt-6">
    <UiDisclosure v-model:open="open" label="Advanced properties" :hint="disclosureHint">
      <div class="space-y-6">
        <ItemStackSection v-if="ef.stackSupported" />
        <div v-if="showsSwitchToggle" class="space-y-6" :class="ef.stackSupported ? 'border-t border-wb-line pt-6' : ''">
          <UiToggle
            :model-value="ef.switchEnabled"
            label="Switch states"
            description="Allow this item to be switched between states (e.g. locked/unlocked, lit/unlit, on/off)."
            @update:model-value="ef.setSwitchEnabled"
          />
          <ItemSwitchFields v-if="ef.switchEnabled" />
        </div>
        <div :class="showsSwitchToggle ? 'border-t border-wb-line pt-6' : ''">
          <ItemResourceSection />
        </div>
        <div class="border-t border-wb-line pt-6">
          <ItemActionGuardsSection />
        </div>
      </div>
    </UiDisclosure>
  </div>
</template>
