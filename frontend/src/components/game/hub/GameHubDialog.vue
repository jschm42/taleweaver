<script setup lang="ts">
/**
 * GameHubDialog — the full-screen dialog behind the action bar. The page column (GameHubNav)
 * switches between the hero sheet, quests, map, log, hints and memories; each page is the former
 * dialog in embedded mode, passed in through a slot named after its tab. The column collapses to
 * an icon rail (remembered per browser); on phones it is a drawer opened from a slim top bar.
 * Esc closes the drawer, else the hub. Styles: skins/hub.css.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { BookOpen, BrainCircuit, HelpCircle, History, Map as MapIcon, Menu, Scroll, User, X } from 'lucide-vue-next'
import { useDialogSkin } from '@/skins/dialogSkin'
import { useMediaQuery } from '@/composables/useMediaQuery'
import type { HubTabId } from '@/composables/useGameHub'
import GameHubNav, { type HubPage } from './GameHubNav.vue'

const props = defineProps<{
  activeTab: HubTabId | null
  /** Counters shown on the page buttons (items carried, memories, ...). */
  badges?: Partial<Record<HubTabId, number>>
}>()

const emit = defineEmits<{
  select: [tab: HubTabId]
  close: []
}>()

const { activeSkin, skinStyle } = useDialogSkin()

const PAGES: HubPage[] = [
  { id: 'hero', label: 'Hero', text: 'Profile, items and equipment', icon: User },
  { id: 'quests', label: 'Quests', text: 'Chapter, quests and awards', icon: Scroll },
  { id: 'map', label: 'Map', text: 'Places you know', icon: MapIcon },
  { id: 'log', label: 'Log', text: 'Checkpoints to return to', icon: History },
  { id: 'hints', label: 'Hints', text: 'Walkthrough for XP', icon: HelpCircle },
  { id: 'guide', label: 'Guide', text: 'How to play & rules', icon: BookOpen },
  { id: 'memories', label: 'Memories', text: 'What the world remembers', icon: BrainCircuit },
]

const COLLAPSED_KEY = 'tw_hub_nav_collapsed'

const isPhone = useMediaQuery('(max-width: 767px)')
const isNarrow = useMediaQuery('(max-width: 1279px)')
const storedCollapsed = localStorage.getItem(COLLAPSED_KEY)
const collapsed = ref(storedCollapsed === null ? isNarrow.value : storedCollapsed === 'true')
const drawerOpen = ref(false)

const activeLabel = computed((): string => PAGES.find((page) => page.id === props.activeTab)?.label ?? 'Journal')

function toggleCollapsed(): void {
  collapsed.value = !collapsed.value
  localStorage.setItem(COLLAPSED_KEY, String(collapsed.value))
}

function select(tab: HubTabId): void {
  drawerOpen.value = false
  emit('select', tab)
}

watch(
  () => props.activeTab,
  (tab) => {
    if (!tab) drawerOpen.value = false
  },
)

function onKeydown(event: KeyboardEvent): void {
  if (event.key !== 'Escape' || !props.activeTab || event.defaultPrevented) return
  event.preventDefault()
  if (drawerOpen.value) {
    drawerOpen.value = false
    return
  }
  emit('close')
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div
        v-if="activeTab"
        class="tw-skin tw-dialog tw-hub fixed inset-0 z-[80] flex"
        :class="{ 'is-phone': isPhone }"
        :data-skin="activeSkin"
        :style="skinStyle"
        role="dialog"
        aria-modal="true"
        :aria-label="activeLabel"
      >
        <header v-if="isPhone" class="tw-hub-bar">
          <button
            type="button"
            class="tw-dialog-icon-button tw-hub-tool"
            aria-label="Journal pages"
            :aria-expanded="drawerOpen"
            @click="drawerOpen = !drawerOpen"
          >
            <Menu class="w-5 h-5" />
          </button>
          <span class="tw-dialog-title tw-hub-bar-title">{{ activeLabel }}</span>
          <button type="button" class="tw-dialog-icon-button tw-hub-tool" aria-label="Close" @click="emit('close')">
            <X class="w-5 h-5" />
          </button>
        </header>

        <Transition name="fade">
          <div v-if="isPhone && drawerOpen" class="tw-hub-scrim" aria-hidden="true" @click="drawerOpen = false"></div>
        </Transition>

        <GameHubNav
          v-show="!isPhone || drawerOpen"
          :pages="PAGES"
          :active-tab="activeTab"
          :collapsed="!isPhone && collapsed"
          :drawer="isPhone"
          :badges="props.badges"
          @select="select"
          @toggle="toggleCollapsed"
          @close="emit('close')"
        />

        <section class="tw-hub-page">
          <slot :name="activeTab" />
        </section>
      </div>
    </Transition>
  </Teleport>
</template>
