<script setup lang="ts">
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import ItemSwitchFields from '@/components/editor/entity/ItemSwitchFields.vue'
import UiSection from '@/components/ui/UiSection.vue'

const ef = useEntityFormContext()
</script>

<template>
  <UiSection v-if="['SWITCH', 'CONTAINER_SWITCH'].includes(ef.currentItemType)" title="Switch" class="border-t border-wb-line pt-6">
    <ItemSwitchFields />
  </UiSection>
</template>
