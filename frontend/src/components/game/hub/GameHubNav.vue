<script setup lang="ts">
/**
 * GameHubNav — the page column of the game hub. Wide: a column of page buttons with name, one-line
 * description and key; collapsed: an icon rail. On phones the hub shows it as a drawer (`drawer`).
 * Styles: skins/hub.css.
 */
import type { Component } from 'vue'
import { PanelLeftClose, PanelLeftOpen, X } from 'lucide-vue-next'
import { HUB_SHORTCUTS, type HubTabId } from '@/composables/useGameHub'

export interface HubPage {
  id: HubTabId
  label: string
  text: string
  icon: Component
}

const props = defineProps<{
  pages: HubPage[]
  activeTab: HubTabId | null
  collapsed: boolean
  /** Shown as a drawer over the page (phones): no collapse button. */
  drawer: boolean
  badges?: Partial<Record<HubTabId, number>>
}>()

const emit = defineEmits<{
  select: [tab: HubTabId]
  toggle: []
  close: []
}>()

function tooltip(page: HubPage): string {
  return `${page.label} (${HUB_SHORTCUTS[page.id]})`
}
</script>

<template>
  <nav class="tw-hub-nav" :class="{ 'is-collapsed': props.collapsed, 'is-drawer': props.drawer }" aria-label="Journal pages">
    <div class="tw-hub-nav-tools">
      <button type="button" class="tw-dialog-icon-button tw-hub-tool" aria-label="Close (Esc)" title="Close (Esc)" @click="emit('close')">
        <X class="w-5 h-5" />
      </button>
      <button
        v-if="!props.drawer"
        type="button"
        class="tw-dialog-icon-button tw-hub-tool"
        :aria-label="props.collapsed ? 'Expand the page list' : 'Collapse the page list'"
        :title="props.collapsed ? 'Expand' : 'Collapse'"
        :aria-expanded="!props.collapsed"
        @click="emit('toggle')"
      >
        <PanelLeftOpen v-if="props.collapsed" class="w-5 h-5" />
        <PanelLeftClose v-else class="w-5 h-5" />
      </button>
    </div>

    <button
      v-for="page in props.pages"
      :key="page.id"
      type="button"
      class="tw-hub-tab"
      :class="{ 'is-active': page.id === props.activeTab }"
      :aria-current="page.id === props.activeTab ? 'page' : undefined"
      :aria-label="props.collapsed ? tooltip(page) : undefined"
      :aria-keyshortcuts="`${HUB_SHORTCUTS[page.id]} Alt+${HUB_SHORTCUTS[page.id]}`"
      :title="tooltip(page)"
      @click="emit('select', page.id)"
    >
      <span class="tw-hub-tab-icon-wrap">
        <component :is="page.icon" class="tw-hub-tab-icon" aria-hidden="true" />
        <span v-if="props.collapsed && props.badges?.[page.id]" class="tw-hub-tab-dot" aria-hidden="true"></span>
      </span>
      <template v-if="!props.collapsed">
        <span class="tw-hub-tab-copy">
          <span class="tw-dialog-title tw-hub-tab-title">{{ page.label }}</span>
          <span class="tw-muted tw-hub-tab-text">{{ page.text }}</span>
        </span>
        <span v-if="props.badges?.[page.id]" class="tw-hub-tab-badge">{{ props.badges[page.id] }}</span>
        <kbd v-if="!props.drawer" class="tw-hub-kbd" aria-hidden="true">{{ HUB_SHORTCUTS[page.id] }}</kbd>
      </template>
    </button>
  </nav>
</template>
