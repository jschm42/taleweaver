<script setup lang="ts">
/** Action Ideas popup of the dock's Ideas card: up to five suggestions and a shuffle button. */
import { RefreshCw, Sparkles, X } from 'lucide-vue-next'

const props = defineProps<{
  suggestions?: string[]
  isShuffling: boolean
}>()

const emit = defineEmits<{
  shuffle: []
  close: []
  select: [suggestion: string]
}>()
</script>

<template>
  <div
    class="ideas-popup rounded-2xl bg-slate-900/95 backdrop-blur-xl border border-amber-500/35 shadow-[0_14px_42px_rgba(0,0,0,0.82)] p-3.5 z-50 flex flex-col gap-2.5"
  >
    <!-- Popup Header -->
    <div class="flex items-center justify-between pb-2 border-b border-slate-800/90">
      <div class="flex items-center gap-1.5">
        <Sparkles class="w-4 h-4 text-amber-400" />
        <span class="text-xs font-black uppercase tracking-wider text-amber-200">Action Ideas</span>
      </div>
      <div class="flex items-center gap-1">
        <button
          type="button"
          @click="emit('shuffle')"
          class="p-2 sm:p-1 rounded-lg text-slate-400 hover:text-amber-300 hover:bg-amber-500/10 transition-colors cursor-pointer"
          title="Regenerate Ideas (/shuffle)"
        >
          <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': props.isShuffling }" />
        </button>
        <button
          type="button"
          @click="emit('close')"
          class="p-2 sm:p-1 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors cursor-pointer"
          title="Close"
        >
          <X class="w-3.5 h-3.5" />
        </button>
      </div>
    </div>

    <!-- Suggestions List -->
    <div v-if="props.suggestions?.length" class="ideas-popup-list flex flex-col gap-1.5 overflow-y-auto custom-scrollbar">
      <button
        v-for="(suggestion, sIdx) in props.suggestions.slice(0, 5)"
        :key="sIdx"
        type="button"
        @click="emit('select', suggestion)"
        class="w-full text-left flex items-center gap-2.5 px-3 py-3 sm:py-2 rounded-xl bg-slate-950/65 hover:bg-amber-500/15 border border-slate-800/80 hover:border-amber-400/50 text-slate-200 hover:text-amber-200 text-sm sm:text-xs font-semibold transition-all group/item active:scale-[0.98] cursor-pointer"
      >
        <span class="w-1.5 h-1.5 rounded-full bg-amber-400/60 group-hover/item:bg-amber-400 shrink-0 transition-colors"></span>
        <span class="flex-1 leading-snug">{{ suggestion }}</span>
      </button>
    </div>

    <!-- Empty / Loading State -->
    <div v-else class="py-5 text-center text-slate-400 text-xs flex flex-col items-center gap-2">
      <Sparkles class="w-5 h-5 text-amber-400/80 animate-spin" />
      <span class="font-medium">Generating situation-aware ideas...</span>
    </div>
  </div>
</template>

<style scoped>
/* ── Ideas popup (scalable across small & short viewports) ─────────────── */
.ideas-popup {
  position: absolute;
  bottom: calc(100% + var(--dock-base) * 0.55);
  right: 0;
  width: clamp(16.5rem, 78vw, 24rem);
  max-width: calc(100vw - 1.5rem);
}

.ideas-popup-list {
  max-height: min(16rem, 42dvh);
}

@media (max-height: 480px) {
  .ideas-popup {
    right: auto;
    left: 0;
    width: 22rem;
  }
}

@media (max-width: 639px) {
  .ideas-popup {
    right: 0;
    left: 0;
    bottom: calc(100% + 0.6rem);
    width: auto;
    max-width: none;
  }
}

.custom-scrollbar::-webkit-scrollbar {
  width: 5px;
}
.custom-scrollbar::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.15);
  border-radius: 4px;
}
</style>
