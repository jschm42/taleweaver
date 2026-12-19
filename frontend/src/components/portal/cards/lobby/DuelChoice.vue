<script setup lang="ts" generic="T extends string">
import { nextTick, ref } from 'vue'

/** One setting with a few options next to each other and a line that explains the chosen one. */
const model = defineModel<T>({ required: true })

const props = defineProps<{
  label: string
  options: { value: T; label: string; hint: string }[]
}>()

const group = ref<HTMLElement | null>(null)

async function move(step: number): Promise<void> {
  const index = props.options.findIndex((option) => option.value === model.value)
  model.value = props.options[(index + step + props.options.length) % props.options.length].value
  await nextTick()
  group.value?.querySelector<HTMLElement>('[aria-checked="true"]')?.focus()
}
</script>

<template>
  <div class="space-y-2">
    <h4 class="text-sm font-semibold text-slate-200">{{ label }}</h4>
    <div
      ref="group"
      role="radiogroup"
      :aria-label="label"
      class="flex gap-1 rounded-xl bg-slate-950/70 p-1"
      @keydown.right.prevent="move(1)"
      @keydown.left.prevent="move(-1)"
    >
      <button
        v-for="option in options"
        :key="option.value"
        type="button"
        role="radio"
        :aria-checked="model === option.value"
        :tabindex="model === option.value ? 0 : -1"
        class="flex-1 rounded-lg px-2 py-2 text-sm font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
        :class="model === option.value ? 'bg-amber-400 text-slate-950' : 'text-slate-300 hover:bg-white/10 hover:text-white'"
        @click="model = option.value"
      >
        {{ option.label }}
      </button>
    </div>
    <p class="text-xs text-slate-400">{{ options.find((option) => option.value === model)?.hint }}</p>
  </div>
</template>
