<script setup lang="ts">
import { computed } from 'vue'
import { ShieldCheck } from 'lucide-vue-next'
import {
  AUTHOR_RATING_NOTE,
  formatAgeRating,
  formatAgeRatingLong,
  formatContentWarnings,
  isFamilyRating,
} from '@/utils/contentRating'

/** Small shield marking adventures their author rated 6+ or 12+; renders nothing otherwise. */
const props = defineProps<{
  ageRating?: number | null
  contentWarnings?: string[] | null
}>()

const shown = computed(() => isFamilyRating(props.ageRating))
const hint = computed(() => {
  const warnings = formatContentWarnings(props.contentWarnings)
  const base = `${formatAgeRatingLong(props.ageRating)} · ${AUTHOR_RATING_NOTE}`
  return warnings ? `${base} · Content warnings: ${warnings}` : base
})
</script>

<template>
  <span
    v-if="shown"
    class="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-md border border-emerald-400/40 bg-slate-950/80 text-emerald-300 text-[9px] font-black tracking-wider backdrop-blur-md"
    :title="hint"
    :aria-label="hint"
    role="img"
  >
    <ShieldCheck class="w-3 h-3" aria-hidden="true" />
    <span aria-hidden="true">{{ formatAgeRating(props.ageRating) }}</span>
  </span>
</template>
