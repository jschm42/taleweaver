<script setup lang="ts">
import { computed } from 'vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'

/** Pick any number of scenes; the list holds upper-case scene ids. */
const props = defineProps<{
  label: string
  hint: string
  emptyLabel: string
  scenes: { id: string; name?: string }[]
}>()

const selected = defineModel<string[]>({ default: () => [] })
const badge = computed(() => (selected.value.length ? `${selected.value.length} selected` : props.emptyLabel))

function isSelected(id: string): boolean {
  return selected.value.some((entry) => entry.toUpperCase() === id.toUpperCase())
}

function toggle(id: string): void {
  const upper = id.toUpperCase()
  selected.value = isSelected(id)
    ? selected.value.filter((entry) => entry.toUpperCase() !== upper)
    : [...selected.value, upper]
}
</script>

<template>
  <div class="space-y-2">
    <div class="flex items-center justify-between gap-3">
      <p class="wb-label">{{ label }}</p>
      <UiBadge>{{ badge }}</UiBadge>
    </div>
    <p class="wb-hint">{{ hint }}</p>
    <div
      v-if="scenes.length"
      class="grid max-h-48 grid-cols-1 gap-2 overflow-y-auto rounded-md border border-wb-line p-2 sm:grid-cols-2"
    >
      <UiCheckbox
        v-for="scene in scenes"
        :key="scene.id"
        :model-value="isSelected(scene.id)"
        :label="scene.name || scene.id"
        :description="scene.id"
        @update:model-value="toggle(scene.id)"
      />
    </div>
    <p v-else class="wb-hint">This adventure has no scenes yet.</p>
  </div>
</template>
