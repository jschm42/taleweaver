<script setup lang="ts">
/**
 * SceneSidebar — Passages, Discoveries and scene switches as compact tile panels in a
 * right-hand column. Used on wide screens instead of the corresponding story tabs.
 */
import PassagesPanel from './tabs/PassagesPanel.vue'
import DiscoveriesPanel from './tabs/DiscoveriesPanel.vue'
import SwitchesPanel from './tabs/SwitchesPanel.vue'

const props = defineProps<{
  sceneExits: any[]
  items: any[]
  sceneSwitches: any[]
  currentSceneName?: string | null
  isEvaluating?: boolean
}>()

const emit = defineEmits<{
  switchFlip: [entity: any]
  switchContextmenu: [entity: any, event: MouseEvent]
  traverseExit: [exit: any]
  exitHover: [entity: any, event: MouseEvent]
  exitLeave: []
  itemClick: [item: any]
  itemHover: [item: any, event: MouseEvent]
  itemLeave: []
  itemContextmenu: [item: any, event: MouseEvent]
  takeDirect: [item: any]
}>()
</script>

<template>
  <aside
    v-if="props.sceneExits.length > 0 || props.items.length > 0 || props.sceneSwitches.length > 0"
    class="w-64 xl:w-72 2xl:w-80 shrink-0 flex flex-col gap-4 min-h-0 overflow-y-auto tw-scroll p-1.5"
    aria-label="Scene"
  >
    <section v-if="props.sceneSwitches.length > 0" class="tw-sidebar-group">
      <SwitchesPanel
        :switches="props.sceneSwitches"
        :is-evaluating="props.isEvaluating"
        @switch-flip="(sw) => emit('switchFlip', sw)"
        @switch-contextmenu="(sw, event) => emit('switchContextmenu', sw, event)"
      />
    </section>

    <section v-if="props.sceneExits.length > 0" class="tw-sidebar-group">
      <PassagesPanel
        compact
        :scene-exits="props.sceneExits"
        :current-scene-name="props.currentSceneName"
        :is-evaluating="props.isEvaluating"
        @traverse-exit="(exit) => emit('traverseExit', exit)"
        @exit-hover="(entity, event) => emit('exitHover', entity, event)"
        @exit-leave="emit('exitLeave')"
      />
    </section>

    <section v-if="props.items.length > 0" class="tw-sidebar-group">
      <DiscoveriesPanel
        compact
        :items="props.items"
        :is-evaluating="props.isEvaluating"
        @item-click="(item) => emit('itemClick', item)"
        @item-hover="(item, event) => emit('itemHover', item, event)"
        @item-leave="emit('itemLeave')"
        @item-contextmenu="(item, event) => emit('itemContextmenu', item, event)"
        @take-direct="(item) => emit('takeDirect', item)"
      />
    </section>
  </aside>
</template>

<style scoped>
/* No panel background: the groups sit directly on the scene image (test layout). */
.tw-sidebar-group {
  color: var(--tw-panel-ink);
}

/* Without a panel behind them, headings get a small plate in the skin's panel color, which stays
   readable on bright and dark scenes alike; loose text and tiles get a shadow. */
.tw-sidebar-group :deep(.tw-panel-title) {
  padding: 0.3rem 0.6rem;
  border-radius: min(var(--tw-card-radius), 0.5rem);
  background: var(--tw-panel-bg);
}

.tw-sidebar-group :deep(.tw-muted) {
  text-shadow:
    0 1px 2px rgba(0, 0, 0, 0.95),
    0 0 10px rgba(0, 0, 0, 0.8);
}

.tw-sidebar-group :deep(.tw-card) {
  box-shadow:
    0 4px 12px rgba(0, 0, 0, 0.6),
    0 1px 3px rgba(0, 0, 0, 0.5);
}
</style>
