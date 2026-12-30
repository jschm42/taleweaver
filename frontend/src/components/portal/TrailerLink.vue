<script setup lang="ts">
import { Clapperboard } from 'lucide-vue-next'

/** Opens an adventure's trailer on YouTube in a new tab; nothing is loaded from there before. */
const props = defineProps<{ url: string; title: string }>()
</script>

<template>
  <a
    :href="props.url"
    target="_blank"
    rel="noopener noreferrer"
    class="tale-chip px-2 sm:px-2.5 py-0.5 sm:py-1 rounded-full text-[9px] sm:text-[11px] font-bold tracking-wide flex items-center gap-1.5 transition-[filter] hover:brightness-125"
    title="Watch the trailer on YouTube (opens a new tab)"
    :aria-label="`Trailer: watch ${props.title} on YouTube (opens a new tab)`"
    @click.stop
  >
    <Clapperboard class="w-3 h-3 sm:w-3.5 sm:h-3.5" aria-hidden="true" />
    <span>Trailer</span>
  </a>
</template>
