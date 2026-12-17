<script setup lang="ts">
import UiField from '@/components/ui/UiField.vue'
import UiSelect, { type SelectOption } from '@/components/ui/UiSelect.vue'

/**
 * The chapter a quest or award belongs to (`sequence_id`). The Game Master sees it from that
 * chapter on (docs/specs/gm_context.md); empty means adventure-wide. Hidden without chapters.
 */
const model = defineModel<string>({ default: '' })

defineProps<{
  options: SelectOption[]
}>()
</script>

<template>
  <UiField
    v-if="options.length"
    label="Chapter"
    hint="The Game Master only sees it from this chapter on; leave empty for the whole adventure."
  >
    <UiSelect
      :model-value="model || ''"
      :options="[{ value: '', label: 'Whole adventure' }, ...options]"
      @update:model-value="(v) => (model = String(v || ''))"
    />
  </UiField>
</template>
