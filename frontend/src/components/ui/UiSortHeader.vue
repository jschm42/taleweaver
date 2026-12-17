<script setup lang="ts">
/** Header cell of a sortable table column; state from `useTableSort`. */
import { ArrowDown, ArrowUp } from 'lucide-vue-next'

defineProps<{
  label: string
  /** Current order of this column, `null` when another column is sorted. */
  order: 'ascending' | 'descending' | null
}>()
const emit = defineEmits<{ sort: [] }>()
</script>

<template>
  <th scope="col" class="px-3 py-2" :aria-sort="order ?? 'none'">
    <button
      type="button"
      class="flex items-center gap-1 rounded-md hover:text-wb-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
      @click="emit('sort')"
    >
      {{ label }}
      <component :is="order === 'ascending' ? ArrowUp : ArrowDown" v-if="order" class="h-3.5 w-3.5" aria-hidden="true" />
    </button>
  </th>
</template>
