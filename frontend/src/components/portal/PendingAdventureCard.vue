<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted } from 'vue'
import { X } from 'lucide-vue-next'
import { GENERATION_SAYINGS } from '@/composables/useApi'

const props = defineProps<{
  pending: {
    adventureId: string
    title: string
    status: string
    hasError: boolean
    kind: 'creation' | 'import'
  }
  loadingWordIndex: number
}>()

const emit = defineEmits<{
  (e: 'removeFailed', adventureId: string, kind: 'creation' | 'import'): void
  (e: 'retry', adventureId: string): void
  (e: 'cancel', adventureId: string): void
  (e: 'click'): void
}>()

// Only a creation has a generation log to open; an import is a single request.
const isCreation = computed(() => props.pending.kind === 'creation')

const currentSaying = ref(GENERATION_SAYINGS[Math.floor(Math.random() * GENERATION_SAYINGS.length)])
let sayingTimer: number | null = null

function updateSaying() {
  const randomIndex = Math.floor(Math.random() * GENERATION_SAYINGS.length)
  currentSaying.value = GENERATION_SAYINGS[randomIndex]
}

onMounted(() => {
  sayingTimer = window.setInterval(updateSaying, 5000)
})

onUnmounted(() => {
  if (sayingTimer) {
    clearInterval(sayingTimer)
  }
})
</script>

<template>
  <div 
    class="adventure-card flex flex-col rounded-2xl border bg-aether-surface/30 relative overflow-hidden group transition-all duration-200 h-full w-full min-h-[260px]"
    :class="[isCreation ? 'cursor-pointer' : '', props.pending.hasError 
      ? 'border-red-500/30 hover:border-red-500/50 hover:shadow-[0_0_20px_rgba(239,68,68,0.1)]' 
      : 'border-white/10 hover:border-aether-primary/40 hover:shadow-[0_0_20px_rgba(56,189,248,0.05)]']"
    @click="emit('click')"
  >
    <div class="absolute inset-0 animate-shimmer opacity-30 pointer-events-none"></div>
    
    <!-- Placeholder Cover Area -->
    <div class="flex-1 min-h-[140px] w-full bg-white/5 flex flex-col items-center justify-center border-b border-white/5 relative p-3 sm:p-6 text-center">
      <div class="w-9 h-9 sm:w-12 sm:h-12 rounded-full bg-aether-primary/10 border border-aether-primary/20 flex items-center justify-center mb-1.5 sm:mb-3">
        <i
          :class="[
            'ra text-sm sm:text-lg',
            props.pending.hasError ? 'ra-burning-embers text-red-400' : 'ra-cog text-aether-primary animate-spin',
          ]"
        ></i>
      </div>
      
      <span
        :class="[
          'px-3 py-1 rounded-full text-xs font-black uppercase tracking-widest border',
          props.pending.hasError
            ? 'bg-red-500/15 border-red-500/30 text-red-400'
            : 'bg-aether-primary/15 border-aether-primary/30 text-aether-primary',
        ]"
      >
        {{ props.pending.hasError ? (props.pending.status === 'Cancelled' ? 'Cancelled' : 'Failed') : (props.pending.kind === 'import' ? 'Import' : 'Generating') }}
      </span>

      <!-- Cancel Button -->
      <button
        v-if="!props.pending.hasError && props.pending.kind === 'creation'"
        class="absolute top-3 right-3 p-1.5 rounded-lg bg-black/40 border border-white/10 text-slate-400 hover:text-white hover:bg-black/60 transition-all opacity-0 group-hover:opacity-100"
        @click.stop="emit('cancel', props.pending.adventureId)"
        title="Cancel"
      >
        <X class="w-4 h-4" />
      </button>
    </div>

    <!-- Content Area -->
    <div class="p-2.5 sm:p-5 lg:p-6 lg:pt-5 flex flex-col gap-2 sm:gap-4 flex-1 w-full min-w-0">
      <div class="space-y-1 sm:space-y-2 flex-1 min-w-0">
        <h3 class="text-[11px] sm:text-lg lg:text-xl font-black text-white leading-tight line-clamp-2 sm:line-clamp-1 tracking-tight break-words">
          {{ props.pending.title }}
        </h3>
        
        <div class="hidden sm:block min-w-0">
          <p
            :class="[
              'text-[11px] sm:text-xs font-bold uppercase tracking-widest line-clamp-2 leading-relaxed min-h-[2rem] max-h-[2.75rem] overflow-hidden break-words',
              props.pending.hasError ? 'text-red-400/90' : 'text-slate-500',
            ]"
            :title="props.pending.hasError ? props.pending.status : undefined"
          >
            {{ props.pending.hasError || !isCreation ? props.pending.status : currentSaying }}
          </p>
        </div>
        
        <span
          v-if="isCreation && !props.pending.hasError"
          class="hidden sm:flex text-[10px] font-bold text-sky-400/80 uppercase tracking-widest items-center gap-1.5 mt-1 animate-pulse"
        >
          <span class="w-1.5 h-1.5 rounded-full bg-sky-400"></span>
          Click for details
        </span>
        <span
          v-else-if="isCreation"
          class="hidden sm:flex text-[10px] font-bold text-red-400/80 uppercase tracking-widest items-center gap-1.5 mt-1"
        >
          <span class="w-1.5 h-1.5 rounded-full bg-red-400"></span>
          Click card for log
        </span>
      </div>

      <div class="mt-auto pt-2 sm:pt-4 flex flex-col gap-2">
        <button
          v-if="props.pending.hasError && isCreation"
          type="button"
          class="w-full py-2 sm:py-3.5 rounded-lg sm:rounded-xl bg-aether-primary/15 border border-aether-primary/30 text-aether-primary text-[10px] sm:text-xs font-black uppercase tracking-widest hover:bg-aether-primary/25 transition-colors cursor-pointer"
          @click.stop="emit('retry', props.pending.adventureId)"
        >
          Edit &amp; retry
        </button>
        <button
          v-if="props.pending.hasError"
          class="w-full py-2 sm:py-3.5 rounded-lg sm:rounded-xl bg-red-500/15 border border-red-500/30 text-red-300 text-[10px] sm:text-xs font-black uppercase tracking-widest hover:bg-red-500/25 transition-colors cursor-pointer"
          @click.stop="emit('removeFailed', props.pending.adventureId, props.pending.kind)"
        >
          <span class="sm:hidden">Remove</span>
          <span class="hidden sm:inline">Remove Adventure</span>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.animate-shimmer {
  background: linear-gradient(
    90deg,
    rgba(255, 255, 255, 0) 0%,
    rgba(255, 255, 255, 0.05) 50%,
    rgba(255, 255, 255, 0) 0%
  );
  background-size: 200% 100%;
  animation: shimmer 2s infinite linear;
}

@keyframes shimmer {
  0% { background-position: -200% 0; }
  100% { background-position: 200% 0; }
}
</style>

