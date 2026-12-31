<script setup lang="ts">
/**
 * Menu of the dock on phones and tablets: the cards that do not fit the bar, and below them the
 * header's actions (`sessionItems`). The default slot stands on top.
 */
import { computed } from 'vue'
import type { DockItem } from './dockTypes'

const props = defineProps<{ items: DockItem[]; sessionItems: DockItem[] }>()

const emit = defineEmits<{ select: [item: DockItem] }>()

const groups = computed(() => [props.items, props.sessionItems].filter((group) => group.length))
</script>

<template>
  <div class="dock-more" role="menu" aria-label="More">
    <div class="dock-more-head"><slot /></div>
    <div v-for="(group, index) in groups" :key="index" class="dock-more-group" role="group">
      <button
        v-for="item in group"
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
  </div>
</template>

<style scoped>
.dock-more {
  position: absolute;
  right: 0;
  bottom: calc(100% + 0.6rem);
  left: 0;
  z-index: 50;
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  max-height: calc(100dvh - 9rem);
  overflow-y: auto;
  padding: 0.75rem;
  border: 1px solid color-mix(in srgb, var(--tw-accent, #f59e0b) 35%, transparent);
  border-radius: 1rem;
  background: rgb(15 23 42 / 0.97);
  box-shadow: 0 14px 42px rgb(0 0 0 / 0.82);
}

/* Tablets: the menu hangs above its own card instead of spanning the bar. */
@media (min-width: 640px) and (min-height: 481px) {
  .dock-more {
    left: auto;
    width: 24rem;
  }
}

/* Phones held sideways: as wide as three buttons, up to the top edge. */
@media (min-width: 560px) and (max-height: 480px) {
  .dock-more {
    right: auto;
    width: min(36rem, calc(100vw - 1.5rem));
    max-height: calc(100dvh - 5rem);
    gap: 0.5rem;
  }

  .dock-more .dock-more-group {
    grid-template-columns: repeat(3, 1fr);
  }

  .dock-more .dock-more-group + .dock-more-group {
    padding-top: 0.5rem;
  }

  .dock-more .dock-more-item {
    min-height: 2.5rem;
  }
}

.dock-more-group {
  display: grid;
  flex-shrink: 0;
  grid-template-columns: 1fr 1fr;
  gap: 0.5rem;
}

.dock-more-group + .dock-more-group {
  padding-top: 0.75rem;
  border-top: 1px solid rgb(148 163 184 / 0.2);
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
