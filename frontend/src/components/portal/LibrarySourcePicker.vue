<script setup lang="ts">
import { computed } from 'vue'
import type { UseAdventureLibraryResult } from '@/composables/useAdventureLibrary'

/** Source combo box of the adventure library dialog; hidden while there is only one source. */
const props = defineProps<{
  library: UseAdventureLibraryResult
}>()

const lib = props.library
const { sources, selectedSourceId, sourcesError } = lib.librarySources
const { loading, isSubmitting } = lib

const hasChoice = computed(() => sources.value.length > 1)

function onChange(event: Event): void {
  void lib.changeSource((event.target as HTMLSelectElement).value)
}
</script>

<template>
  <div v-if="hasChoice || sourcesError" class="flex flex-wrap items-center gap-2 mt-3">
    <template v-if="hasChoice">
      <label for="adventure-library-source" class="text-xs text-slate-400 font-bold">Source</label>
      <select
        id="adventure-library-source"
        class="min-w-[12rem] max-w-full rounded-lg bg-slate-800 border border-white/15 text-sm text-white px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:opacity-60 disabled:cursor-not-allowed"
        :value="selectedSourceId"
        :disabled="loading || isSubmitting"
        @change="onChange"
      >
        <option v-for="source in sources" :key="source.id" :value="source.id">{{ source.name }}</option>
      </select>
    </template>
    <p v-if="sourcesError" class="w-full text-xs text-red-300">{{ sourcesError }}</p>
  </div>
</template>
