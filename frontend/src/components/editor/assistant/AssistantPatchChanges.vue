<script setup lang="ts">
import { computed } from 'vue'
import { isSelected, type PatchChange } from '@/composables/editor/assistant/assistantProposals'
import AssistantFieldChange from '@/components/editor/assistant/AssistantFieldChange.vue'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'

/** What a proposal does to one element. Changes can be left out one by one while it is open. */
const props = defineProps<{ change: PatchChange; excluded: ReadonlySet<string>; selectable: boolean }>()
const emit = defineEmits<{ toggle: [key: string] }>()

const selected = computed(() => isSelected(props.change, props.excluded))
const missingElement = computed(() => Boolean(props.change.needs && props.excluded.has(props.change.needs)))
</script>

<template>
  <section class="space-y-2 border-t border-wb-line pt-2">
    <UiCheckbox
      v-if="selectable && change.isNew"
      :model-value="selected"
      :label="change.target"
      :description="change.description"
      @update:model-value="emit('toggle', change.key)"
    />
    <div v-else>
      <h4 class="wb-label break-words !text-wb-strong">{{ change.target }}</h4>
      <p v-if="change.description" class="wb-hint break-words">{{ change.description }}</p>
    </div>
    <p v-if="missingElement" class="wb-hint text-wb-warn-text">Left out together with the new element.</p>
    <div v-for="field in selected ? change.fields : []" :key="field.key" class="space-y-1">
      <UiCheckbox
        v-if="selectable && !change.isNew"
        :model-value="!excluded.has(field.key)"
        :label="field.label"
        @update:model-value="emit('toggle', field.key)"
      />
      <p v-else class="wb-hint text-wb-body">{{ field.label }}</p>
      <AssistantFieldChange v-if="!excluded.has(field.key)" :change="field" :hide-before="change.isNew" />
    </div>
    <div v-if="change.isDeletion">
      <p class="wb-hint text-wb-body">{{ change.usedBy.length ? 'Still used here:' : 'Nothing else names this element.' }}</p>
      <ul v-if="change.usedBy.length" class="wb-hint mt-1 max-h-32 space-y-1 overflow-y-auto">
        <li v-for="line in change.usedBy" :key="line" class="break-words">{{ line.replace(/^- /, '') }}</li>
      </ul>
    </div>
  </section>
</template>
