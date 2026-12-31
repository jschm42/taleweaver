<script setup lang="ts">
/**
 * Ribbon across an upper corner of an adventure card with a short author note (max. 20
 * characters), e.g. "In development". It runs just outside the button in that corner.
 */
withDefaults(defineProps<{ text: string; side?: 'left' | 'right' }>(), { side: 'right' })
</script>

<template>
  <div class="corner-banner" :class="`corner-banner--${side}`">
    <span class="corner-banner__ribbon">{{ text }}</span>
  </div>
</template>

<style scoped>
.corner-banner {
  /* Distance from the card corner to the middle of the ribbon; the visible ribbon is twice as long. */
  --reach: 62px;
  position: absolute;
  inset: 0;
  z-index: 10;
  overflow: hidden;
  border-radius: inherit;
  pointer-events: none;
}

.corner-banner__ribbon {
  position: absolute;
  top: calc(var(--reach) * 0.7071);
  width: calc(var(--reach) * 3);
  padding: 3px 0;
  background: rgb(220 38 38);
  box-shadow: 0 4px 12px rgb(0 0 0 / 0.5);
  color: white;
  font-size: 8px;
  font-weight: 800;
  line-height: 1.4;
  text-align: center;
  text-transform: uppercase;
  white-space: nowrap;
}

.corner-banner--right .corner-banner__ribbon {
  right: calc(var(--reach) * 0.7071);
  transform: translate(50%, -50%) rotate(45deg);
}

.corner-banner--left .corner-banner__ribbon {
  left: calc(var(--reach) * 0.7071);
  transform: translate(-50%, -50%) rotate(-45deg);
}

@media (min-width: 640px) {
  .corner-banner {
    --reach: 76px;
  }

  .corner-banner__ribbon {
    font-size: 10px;
  }
}
</style>
