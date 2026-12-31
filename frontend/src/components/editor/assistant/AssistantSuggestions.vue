<script setup lang="ts">
import type { Suggestion } from '@/composables/editor/assistant/assistantSuggestions'

/** Suggested messages under the input. One scrolling row on phones, else as many rows as needed. */
defineProps<{ suggestions: Suggestion[] }>()
const emit = defineEmits<{ pick: [suggestion: Suggestion] }>()
</script>

<template>
  <ul aria-label="Suggested messages" class="flex gap-1.5 overflow-x-auto p-0.5 sm:flex-wrap">
    <li v-for="suggestion in suggestions" :key="suggestion.message" class="shrink-0 sm:max-w-full sm:shrink">
      <button
        type="button"
        :title="suggestion.message"
        class="wb-hint max-w-full rounded-full border border-wb-line-strong bg-wb-raised px-2.5 py-1 text-left text-wb-body hover:border-wb-ai hover:text-wb-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-ai max-sm:whitespace-nowrap max-sm:py-2"
        @click="emit('pick', suggestion)"
      >
        {{ suggestion.label }}
      </button>
    </li>
  </ul>
</template>
