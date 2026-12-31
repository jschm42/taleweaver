<script setup lang="ts">
/** Phone menu of the dock: the cards that do not fit the bottom bar, as labelled buttons. */
import type { DockItem } from './dockTypes'

const props = defineProps<{ items: DockItem[] }>()

const emit = defineEmits<{ select: [item: DockItem] }>()
</script>

<template>
  <div class="dock-more" role="menu" aria-label="More">
    <button
      v-for="item in props.items"
      :key="item.id"
      type="button"
      role="menuitem"
      class="dock-more-item"
      :style="{ '--tint': item.tint }"
      :title="item.title"
      @click="emit('select', item)"
    >
      <component :is="item.icon" class="dock-more-icon" aria-hidden="true" />
      <span>{{ item.label }}</span>
      <span v-if="item.badge" class="dock-more-badge">{{ item.badge }}</span>
      <span v-else-if="item.dot" class="dock-more-dot" aria-hidden="true"></span>
    </button>
  </div>
</template>

<style scoped>
.dock-more {
  position: absolute;
  right: 0;
  bottom: calc(100% + 0.6rem);
  left: 0;
  z-index: 50;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.5rem;
  padding: 0.75rem;
  border: 1px solid color-mix(in srgb, var(--tw-accent, #f59e0b) 35%, transparent);
  border-radius: 1rem;
  background: rgb(15 23 42 / 0.97);
  box-shadow: 0 14px 42px rgb(0 0 0 / 0.82);
}

.dock-more-item {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  min-height: 3rem;
  padding: 0 0.85rem;
  border: 1px solid color-mix(in srgb, var(--tint) 35%, transparent);
  border-radius: 0.75rem;
  background: rgb(2 6 23 / 0.65);
  color: #e2e8f0;
  font-size: 0.875rem;
  font-weight: 700;
}

.dock-more-item:active {
  background: color-mix(in srgb, var(--tint) 18%, #020617);
}

.dock-more-icon {
  width: 1.25rem;
  height: 1.25rem;
  flex-shrink: 0;
  color: var(--tint);
}

.dock-more-badge {
  margin-left: auto;
  color: var(--tint);
}

.dock-more-dot {
  width: 0.5rem;
  height: 0.5rem;
  margin-left: auto;
  border-radius: 9999px;
  background: var(--tint);
}
</style>
