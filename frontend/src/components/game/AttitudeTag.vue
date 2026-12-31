<script setup lang="ts">
/** AttitudeTag: how an NPC feels about the hero, as a word on its card or (`dot`) a coloured dot. */
import type { NpcAttitude } from '@/utils/attitude'

defineProps<{ attitude: NpcAttitude; dot?: boolean }>()
</script>

<template>
  <span
    class="tw-attitude"
    :class="{ 'tw-attitude--dot': dot }"
    :data-attitude="attitude.value"
    :title="`Attitude towards you: ${attitude.label}`"
  ><span :class="{ 'sr-only': dot }">{{ attitude.label }}</span></span>
</template>

<style scoped>
.tw-attitude {
  display: inline-block;
  color: #cbd5e1;
  font-size: 9px;
  font-weight: 700;
  line-height: 1.3;
  letter-spacing: 0.08em;
  text-transform: capitalize;
  text-shadow: 0 1px 2px #000;
}

.tw-attitude[data-attitude='-2'] { color: #fca5a5; }
.tw-attitude[data-attitude='-1'] { color: #fdba74; }
.tw-attitude[data-attitude='1'] { color: #86efac; }
.tw-attitude[data-attitude='2'] { color: #6ee7b7; }
.tw-attitude--dot {
  position: absolute;
  top: 4px;
  left: 4px;
  z-index: 20;
  width: 8px;
  height: 8px;
  border: 1px solid #000;
  border-radius: 999px;
  background: currentColor;
}
</style>
