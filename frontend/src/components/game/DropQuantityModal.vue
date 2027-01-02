<script setup lang="ts">
import { ref, watch } from 'vue'
import { Minus, Plus } from 'lucide-vue-next'

/**
 * Compact modal to choose how many of an item group or a stack to drop or hand over.
 */
const props = defineProps<{
  open: boolean
  itemName: string
  maxCount: number
  /** What happens to them: "Drop", "Give" or "Take". */
  verb: string
}>()

const emit = defineEmits<{
  close: []
  confirm: [count: number]
}>()

const count = ref(1)

watch(
  () => [props.open, props.maxCount] as const,
  ([open, max]) => {
    if (open) count.value = Math.max(1, Math.min(count.value, max || 1))
  },
  { immediate: true },
)

function setCount(next: number): void {
  const max = Math.max(1, props.maxCount)
  count.value = Math.max(1, Math.min(Math.trunc(next) || 1, max))
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="fixed inset-0 z-[210] flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
    >
      <div
        class="tw-dialog w-full max-w-sm p-5 shadow-2xl space-y-4"
        role="dialog"
        aria-modal="true"
        :aria-label="`${verb} ${itemName}`"
      >
        <div>
          <h3 class="tw-dialog-title text-base font-bold">{{ verb }} {{ itemName }}</h3>
          <p class="tw-muted text-xs mt-1">Choose how many (1–{{ maxCount }}).</p>
        </div>

        <div class="flex items-center justify-center gap-3">
          <button
            type="button"
            class="tw-dialog-button tw-dialog-button--ghost !px-3 !py-2"
            :disabled="count <= 1"
            aria-label="Decrease quantity"
            @click="setCount(count - 1)"
          >
            <Minus class="w-4 h-4" />
          </button>
          <input
            type="number"
            :value="count"
            min="1"
            :max="maxCount"
            class="w-20 rounded-lg border border-white/15 bg-black/40 px-3 py-1.5 text-center font-mono text-base font-bold text-white"
            @input="setCount(Number(($event.target as HTMLInputElement).value))"
          />
          <button
            type="button"
            class="tw-dialog-button tw-dialog-button--ghost !px-3 !py-2"
            :disabled="count >= maxCount"
            aria-label="Increase quantity"
            @click="setCount(count + 1)"
          >
            <Plus class="w-4 h-4" />
          </button>
          <button
            type="button"
            class="tw-dialog-button tw-dialog-button--ghost text-xs"
            @click="setCount(maxCount)"
          >
            All ({{ maxCount }})
          </button>
        </div>

        <div class="flex justify-end gap-2 pt-1">
          <button type="button" class="tw-dialog-button tw-dialog-button--ghost" @click="emit('close')">
            Cancel
          </button>
          <button type="button" class="tw-dialog-button" @click="emit('confirm', count)">
            {{ verb }} {{ count }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>
