<script setup lang="ts">
import { computed } from 'vue'
import { PIP_LAYOUTS } from './diePips'

/**
 * A die as small as the text around it: the face a card asks for (with a plus when higher
 * ones will do too), a question mark for any face, or a burning die for a sacrifice.
 */
const props = defineProps<{ face: number | null; orMore?: boolean; burning?: boolean }>()

const pips = computed(() => (props.face === null ? [] : (PIP_LAYOUTS[props.face] ?? [])))
const symbol = computed(() => (props.face === null ? '?' : String(props.face)))
</script>

<template>
  <svg
    v-if="burning"
    class="inline-block h-[1.5em] w-[1.5em] shrink-0 align-[-0.35em]"
    viewBox="0 0 100 100"
    aria-hidden="true"
  >
    <path fill="#f97316" d="M50 1C55 17 70 22 76 38C80 33 81 27 80 21C93 34 98 50 96 66C93 87 74 99 50 99C26 99 7 87 4 66C2 49 11 38 18 27C20 34 23 38 28 41C28 24 42 17 50 1Z" />
    <path fill="#fde047" d="M51 22C55 34 67 39 71 51C76 48 79 44 80 40C87 50 89 59 88 67C86 83 70 92 50 92C30 92 14 83 12 67C11 58 15 51 20 45C23 51 27 54 33 56C33 41 46 37 51 22Z" />
    <rect x="27" y="45" width="46" height="46" rx="10" fill="#431407" />
    <circle cx="39" cy="57" r="5.5" fill="#fef3c7" />
    <circle cx="50" cy="68" r="5.5" fill="#fef3c7" />
    <circle cx="61" cy="79" r="5.5" fill="#fef3c7" />
  </svg>
  <svg
    v-else
    class="inline-block h-[1.25em] shrink-0 align-[-0.25em]"
    :class="orMore ? 'w-[1.8em]' : 'w-[1.25em]'"
    :viewBox="orMore ? '0 0 144 100' : '0 0 100 100'"
    aria-hidden="true"
  >
    <rect x="5" y="5" width="90" height="90" rx="18" fill="#f8fafc" stroke="#475569" stroke-width="7" />
    <circle v-for="([cx, cy], index) in pips" :key="index" :cx="cx" :cy="cy" r="10" fill="#0f172a" />
    <text
      v-if="pips.length === 0"
      x="50"
      y="54"
      text-anchor="middle"
      dominant-baseline="middle"
      font-family="system-ui, sans-serif"
      font-weight="800"
      :font-size="symbol.length > 1 ? 58 : 74"
      fill="#0f172a"
    >{{ symbol }}</text>
    <path v-if="orMore" d="M104 50H140M122 32V68" stroke="currentColor" stroke-width="11" stroke-linecap="round" />
  </svg>
</template>
