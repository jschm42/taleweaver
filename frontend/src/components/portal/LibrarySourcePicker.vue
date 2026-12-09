<script setup lang="ts">
import { computed } from 'vue'
import type { UseAdventureLibraryResult } from '@/composables/useAdventureLibrary'

/** Source combo box of the adventure library dialog, plus the "Manage sources" button. */
const props = defineProps<{
  library: UseAdventureLibraryResult
}>()

const emit = defineEmits<{
  (e: 'manage'): void
}>()

const lib = props.library
const { sources, selectedSourceId, allowUserSources, sourcesError } = lib.librarySources
const { loading, isSubmitting } = lib

const sharedSources = computed(() => sources.value.filter((source) => !source.editable))
const ownSources = computed(() => sources.value.filter((source) => source.editable))
const disabled = computed(() => loading.value || isSubmitting.value || sources.value.length < 2)

function onChange(event: Event): void {
  void lib.changeSource((event.target as HTMLSelectElement).value)
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-2 mt-3">
    <label for="adventure-library-source" class="text-xs text-slate-400 font-bold">Source</label>
    <select
      id="adventure-library-source"
      class="min-w-[12rem] max-w-full rounded-lg bg-slate-800 border border-white/15 text-sm text-white px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:opacity-60 disabled:cursor-not-allowed"
      :value="selectedSourceId"
      :disabled="disabled"
      @change="onChange"
    >
      <optgroup v-if="sharedSources.length > 0" label="Provided by this server">
        <option v-for="source in sharedSources" :key="source.id" :value="source.id">{{ source.name }}</option>
      </optgroup>
      <optgroup v-if="ownSources.length > 0" label="My sources">
        <option v-for="source in ownSources" :key="source.id" :value="source.id">{{ source.name }}</option>
      </optgroup>
    </select>
    <button
      v-if="allowUserSources"
      type="button"
      class="px-3 py-1.5 rounded-lg border border-white/15 text-slate-300 text-xs font-bold hover:bg-white/5 hover:text-white transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
      :disabled="isSubmitting"
      @click="emit('manage')"
    >
      Manage sources
    </button>
    <p v-if="sourcesError" class="w-full text-xs text-red-300">{{ sourcesError }}</p>
  </div>
</template>
