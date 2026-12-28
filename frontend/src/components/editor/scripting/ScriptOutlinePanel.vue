<script setup lang="ts">
/** The functions defined in a script, beside the code; a click jumps to the definition. */
import { computed, ref } from 'vue'
import { X } from 'lucide-vue-next'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import type { OutlineFunction } from '@/types/scriptOutline'

// Short lists are read faster than filtered.
const FILTER_FROM = 8

const props = defineProps<{ functions: OutlineFunction[]; cursorLine: number }>()
const emit = defineEmits<{ select: [fn: OutlineFunction]; close: [] }>()

const query = ref('')

const visible = computed(() => {
  const needle = query.value.trim().toLowerCase()
  return props.functions.filter((fn) => `${fn.scope ?? ''}.${fn.name}`.toLowerCase().includes(needle))
})
/** The last function that starts at or above the cursor. */
const activeLine = computed(() => props.functions.reduce((line, fn) => (fn.line <= props.cursorLine ? fn.line : line), 0))
</script>

<template>
  <aside class="relative w-44 shrink-0 border-l border-wb-line bg-wb-surface font-wb md:w-56" aria-label="Function outline">
    <div class="absolute inset-0 flex flex-col">
      <div class="flex items-center justify-between gap-2 border-b border-wb-line py-1 pl-3 pr-1">
        <span class="wb-label">Functions</span>
        <UiIconButton :icon="X" label="Close outline" size="sm" @click="emit('close')" />
      </div>
      <div v-if="functions.length >= FILTER_FROM" class="border-b border-wb-line p-2">
        <UiInput v-model="query" type="search" size="sm" placeholder="Filter functions" aria-label="Filter functions" />
      </div>
      <ul v-if="visible.length" class="min-h-0 flex-1 overflow-y-auto py-1">
        <li v-for="fn in visible" :key="fn.line">
          <button
            type="button"
            :aria-current="fn.line === activeLine || undefined"
            :class="[
              'w-full border-l-2 px-3 py-1 text-left transition-colors hover:bg-wb-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-wb-accent',
              fn.line === activeLine ? 'border-wb-accent bg-wb-accent-soft' : 'border-transparent',
            ]"
            @click="emit('select', fn)"
          >
            <span class="wb-mono block truncate text-wb-strong"><span v-if="fn.scope" class="text-wb-muted">{{ fn.scope }}.</span>{{ fn.name }}</span>
            <span class="wb-hint block truncate">Line {{ fn.line }}<template v-if="fn.params"> · {{ fn.params }}</template></span>
          </button>
        </li>
      </ul>
      <p v-else class="wb-hint p-3">{{ functions.length ? 'No function matches the filter.' : 'This script defines no functions.' }}</p>
    </div>
  </aside>
</template>
