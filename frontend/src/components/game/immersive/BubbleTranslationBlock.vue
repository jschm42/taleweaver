<script setup lang="ts">
import { Languages, X } from 'lucide-vue-next'

defineProps<{
  text: string
  language: string
}>()

const emit = defineEmits<{
  close: []
}>()
</script>

<template>
  <div
    class="tw-reading-translation mt-2 border-t border-current/15 pt-2 text-[0.9em] leading-relaxed opacity-85"
    @click.stop
  >
    <div class="mb-1 flex items-center justify-between gap-2 text-[10px] font-bold uppercase tracking-wider opacity-70">
      <span class="flex items-center gap-1">
        <Languages class="h-3 w-3" />
        <span>{{ language }}</span>
      </span>
      <button
        type="button"
        class="rounded p-1 hover:bg-white/10 cursor-pointer"
        title="Hide translation"
        aria-label="Hide translation"
        @click.stop="emit('close')"
      >
        <X class="h-3 w-3" />
      </button>
    </div>
    <p class="whitespace-pre-wrap">{{ text }}</p>
  </div>
</template>
