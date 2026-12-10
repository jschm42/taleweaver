<script setup lang="ts">
import { computed } from 'vue'
import { ShieldCheck } from 'lucide-vue-next'
import { formatAgeRatingLong, formatContentWarnings, pgFlag } from '@/utils/contentRating'

/** Small shield marking adventures rated PG (6+) or PG-13 (12+); renders nothing otherwise. */
const props = defineProps<{
  ageRating?: number | null
  contentWarnings?: string[] | null
}>()

const flag = computed(() => pgFlag(props.ageRating))
const hint = computed(() => {
  const warnings = formatContentWarnings(props.contentWarnings)
  const base = `Rated ${formatAgeRatingLong(props.ageRating)}`
  return warnings ? `${base} · Content warnings: ${warnings}` : base
})
</script>

<template>
  <span
    v-if="flag"
    class="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-md border border-emerald-400/40 bg-slate-950/80 text-emerald-300 text-[9px] font-black tracking-wider backdrop-blur-md"
    :title="hint"
    :aria-label="hint"
    role="img"
  >
    <ShieldCheck class="w-3 h-3" aria-hidden="true" />
    <span aria-hidden="true">{{ flag }}</span>
  </span>
</template>
