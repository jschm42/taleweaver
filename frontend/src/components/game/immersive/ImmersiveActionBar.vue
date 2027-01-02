<script setup lang="ts">
/**
 * ImmersiveActionBar — the ornate playing-card dock under the story feed.
 *
 * Quick access to Quests, World Map, Hero Sheet, Chronicles, Hint, Memories, Rest, Auto-Play (and
 * Debug) as a fanned hand of collector cards: each card shows its artwork (src/assets/menu-cards) with a
 * gilded frame. Hovering or focusing a card magnifies it prominently out of the hand, while
 * neighbours part and scale smoothly. The ornamental in-game clock sits left of the cards and
 * the experience counter right of them on wide screens.
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import {
  Scroll,
  Map as MapIcon,
  User,
  History,
  BrainCircuit,
  Terminal,
  Sparkles,
  Ellipsis,
  HelpCircle,
  Bot,
  MoonStar,
  Ear,
} from 'lucide-vue-next'
import { useDockMagnification } from '@/composables/useDockMagnification'
import { getImageUrl, getOriginalImageUrl } from '@/utils/game_icons'
import { HINT_SHORTCUT, HUB_SHORTCUTS, type HubTabId } from '@/composables/useGameHub'
import DockIdeasPopup from './DockIdeasPopup.vue'
import DockMoreMenu from './DockMoreMenu.vue'
import { slotKey } from './actionMenuKeys'
import { splitDockItems, type DockItem } from './dockTypes'
import { useCompactDock, useShortDock } from '@/composables/useViewport'
import FooterClock from './FooterClock.vue'
import FooterXp from './FooterXp.vue'
import type { GameTimeView } from './gameClockTime'
import autoplayArt from '@/assets/menu-cards/autoplay.webp'
import heroArt from '@/assets/menu-cards/hero.webp'
import hintsArt from '@/assets/menu-cards/hints.webp'
import ideasArt from '@/assets/menu-cards/ideas.webp'
import logArt from '@/assets/menu-cards/log.webp'
import mapArt from '@/assets/menu-cards/map.webp'
import memoriesArt from '@/assets/menu-cards/memories.webp'
import questsArt from '@/assets/menu-cards/quests.webp'
import restArt from '@/assets/menu-cards/rest.webp'

const props = defineProps<{
  inventory?: unknown[]
  trackedQuest?: unknown
  worldMemories?: unknown[]
  inventoryGlow?: boolean
  mapGlow?: boolean
  questGlow?: boolean
  promptSuggestions?: string[]
  canSendInput?: boolean
  debugMode?: boolean
  gameTime?: GameTimeView | null
  clockTick?: boolean
  exp?: number
  /** The protagonist's portrait; the Hero card shows it instead of the generic artwork. */
  heroImage?: string | null
  /** The Play-Agent plays for the player; the Auto-Play card then opens its panel. */
  agentActive?: boolean
  /** The Auto-Play card can start the agent (game running, input not locked). */
  canStartAgent?: boolean
  /** The adventure's clock runs, so the hero can rest or wait. */
  canRest?: boolean
  /** Someone here can talk, so listening mode may start (phones: entry in the More menu). */
  listenAvailable?: boolean
  /** Listening mode runs; the entry then stops it. */
  listeningActive?: boolean
  /** The header's actions for the More menu, on devices without a mouse (see useSessionMenu). */
  sessionItems?: DockItem[]
}>()

const emit = defineEmits<{
  openQuests: []
  openMap: []
  openSheet: []
  openChronicles: []
  openHint: []
  openMemories: []
  openDebug: []
  openPlayAgent: []
  openRest: []
  toggleListening: []
  shuffleSuggestions: []
  selectSuggestion: [suggestion: string]
  /** A card did its job (the More and Ideas cards only open their popup). */
  used: []
}>()

// --- Hero card: the protagonist's portrait (thumbnail -> full image -> generic artwork) ---
const heroArtStage = ref<'thumb' | 'full' | 'generic'>('thumb')
watch(
  () => props.heroImage,
  () => {
    heroArtStage.value = 'thumb'
  },
)

const heroCardArt = computed((): string => {
  const path = props.heroImage
  if (!path || heroArtStage.value === 'generic') return heroArt
  if (heroArtStage.value === 'full') return getOriginalImageUrl(path) || heroArt
  return getImageUrl(path, { thumbnail: true }) || heroArt
})

function onHeroArtError(): void {
  heroArtStage.value = heroArtStage.value === 'thumb' ? 'full' : 'generic'
}

/** Card tooltip with the page's key (see useGameHub). */
function withKey(title: string, tab: HubTabId, extra?: string): string {
  const key = HUB_SHORTCUTS[tab]
  return extra ? `${title} (${key}, ${extra})` : `${title} (${key})`
}

// Phones have no room for the ear button next to the input, so it moves into the More menu.
const isCompact = useCompactDock()
const offersListening = computed((): boolean =>
  isCompact.value && (Boolean(props.listeningActive) || Boolean(props.listenAvailable && props.canSendInput && !props.agentActive)))

const allItems = computed<DockItem[]>(() => {
  const items: DockItem[] = [
    {
      id: 'quests',
      art: questsArt,
      label: 'Quests',
      title: withKey('Open Quest Log', 'quests'),
      icon: Scroll,
      tint: '#fbbf24',
      glow: props.questGlow,
      dot: Boolean(props.trackedQuest),
      action: () => emit('openQuests'),
    },
    {
      id: 'map',
      art: mapArt,
      label: 'Map',
      title: withKey('Open World Map', 'map'),
      icon: MapIcon,
      tint: '#38bdf8',
      glow: props.mapGlow,
      action: () => emit('openMap'),
    },
    {
      id: 'hero',
      art: heroCardArt.value,
      portrait: heroCardArt.value !== heroArt,
      label: 'Hero',
      title: withKey('Open Character Sheet & Inventory', 'hero', 'I for the inventory'),
      icon: User,
      tint: '#34d399',
      glow: props.inventoryGlow,
      badge: props.inventory?.length || 0,
      action: () => emit('openSheet'),
    },
    {
      id: 'log',
      art: logArt,
      label: 'Log',
      title: withKey('Open Chronicles Timeline', 'log'),
      icon: History,
      tint: '#818cf8',
      action: () => emit('openChronicles'),
    },
    {
      id: 'hints',
      art: hintsArt,
      label: 'Hint',
      title: `Call Buzz for a hint (${HINT_SHORTCUT})`,
      icon: HelpCircle,
      tint: '#f59e0b',
      action: () => emit('openHint'),
    },
    {
      id: 'memories',
      art: memoriesArt,
      label: 'Memories',
      title: withKey('World Memories & Chronicle', 'memories'),
      icon: BrainCircuit,
      tint: '#c084fc',
      badge: props.worldMemories?.length || 0,
      action: () => emit('openMemories'),
    },
  ]
  if (offersListening.value) {
    items.push({
      id: 'listen',
      label: props.listeningActive ? 'Stop listening' : 'Listen',
      title: props.listeningActive
        ? 'Stop listening to the characters here'
        : 'Keep quiet while the characters here talk with each other',
      icon: Ear,
      tint: '#38bdf8',
      dot: props.listeningActive,
      action: () => emit('toggleListening'),
    })
  }
  if (props.canRest && !props.agentActive) {
    items.push({
      id: 'rest',
      art: restArt,
      label: 'Rest',
      title: 'Rest or wait for a few hours or a whole night',
      icon: MoonStar,
      tint: '#a5b4fc',
      action: () => emit('openRest'),
    })
  }
  if (props.agentActive || props.canStartAgent) {
    items.push({
      id: 'autoplay',
      art: autoplayArt,
      label: 'Auto-Play',
      title: props.agentActive
        ? 'Show the Play-Agent panel'
        : 'Let the Play-Agent play as your hero (you can pause or stop it at any time)',
      icon: Bot,
      tint: '#2dd4bf',
      dot: props.agentActive,
      action: () => emit('openPlayAgent'),
    })
  }
  if (props.debugMode) {
    items.push({
      id: 'debug',
      label: 'Debug',
      title: 'Open Unified Debug Inspector',
      icon: Terminal,
      tint: '#22d3ee',
      action: () => emit('openDebug'),
    })
  }
  return items
})

// Phones and upright tablets show the most used cards; everything else moves into the More menu.
const isShort = useShortDock()
const dockItems = computed((): DockItem[] => splitDockItems(allItems.value, isShort.value).bar)
const moreItems = computed((): DockItem[] => splitDockItems(allItems.value, isShort.value).more)
const hasMore = computed((): boolean => moreItems.value.length + (props.sessionItems?.length ?? 0) > 0)
const moreHasNews = computed((): boolean => moreItems.value.some((item) => item.dot || item.badge))
const showMoreMenu = ref(false)
const moreWrapperRef = ref<HTMLElement | null>(null)

function onMoreSelect(item: DockItem): void {
  showMoreMenu.value = false
  item.action()
  emit('used')
}

const moreIndex = computed((): number => dockItems.value.length)
const ideasIndex = computed((): number => moreIndex.value + (hasMore.value ? 1 : 0))
const ideasCount = computed((): number => Math.min(props.promptSuggestions?.length || 0, 5))

// Dock magnification over all cards (the Ideas card is the last one).
const dockRef = ref<HTMLElement | null>(null)
const dock = useDockMagnification(dockRef, () => ideasIndex.value + 1, {
  maxScale: 1.72,
  radiusFactor: 2.1,
})

const showIdeasPopup = ref(false)
const ideasWrapperRef = ref<HTMLElement | null>(null)
const isShuffling = ref(false)

function isCardSelected(idx: number): boolean {
  if (idx === ideasIndex.value && showIdeasPopup.value && dock.activeIndex.value === null) {
    return true
  }
  return dock.activeIndex.value === idx
}

function isCardNeighbor(idx: number): boolean {
  const active = dock.activeIndex.value ?? (showIdeasPopup.value ? ideasIndex.value : null)
  if (active === null) return false
  return Math.abs(idx - active) === 1
}

function cardScale(idx: number): number {
  const s = dock.scaleOf(idx)
  if (idx === ideasIndex.value && showIdeasPopup.value && dock.activeIndex.value === null) {
    return Math.max(s, 1.46)
  }
  return s
}

/**
 * Parabolic fan arc: cards tilt away from the center and curve along a natural hand arc.
 * `--arc` is a unitless factor multiplied by `--dock-base` in CSS so it scales at every resolution.
 */
function itemStyle(idx: number, tint: string): Record<string, string | number> {
  const total = ideasIndex.value + 1
  const offset = idx - (total - 1) / 2
  const absOffset = Math.abs(offset)
  return {
    '--i': idx,
    '--s': Number(cardScale(idx).toFixed(3)),
    '--push': Number(dock.pushOf(idx).toFixed(3)),
    '--tint': tint,
    '--rot': `${(offset * 2.2).toFixed(2)}deg`,
    '--arc': (absOffset * absOffset * 0.011 + absOffset * 0.014).toFixed(4),
  }
}

// Short "launch" bounce of the clicked card.
const bouncingId = ref<string | null>(null)
let bounceTimer: number | null = null

function bounce(id: string): void {
  bouncingId.value = null
  if (bounceTimer !== null) window.clearTimeout(bounceTimer)
  requestAnimationFrame(() => {
    bouncingId.value = id
  })
  bounceTimer = window.setTimeout(() => {
    bouncingId.value = null
    bounceTimer = null
  }, 650)
}

function activate(item: DockItem): void {
  bounce(item.id)
  item.action()
  emit('used')
}

/** Uses the card at a position of the bar, as its digit key does. */
function activateSlot(index: number): void {
  const item = dockItems.value[index]
  if (item) {
    closePopups()
    activate(item)
    return
  }
  if (hasMore.value && index === moreIndex.value) {
    closeIdeasPopup()
    showMoreMenu.value = !showMoreMenu.value
    return
  }
  if (index === ideasIndex.value) toggleIdeasPopup()
}

function closePopups(): void {
  showMoreMenu.value = false
  closeIdeasPopup()
}

defineExpose({ activateSlot, closePopups })

function toggleIdeasPopup(): void {
  bounce('ideas')
  if (showIdeasPopup.value) {
    closeIdeasPopup()
  } else {
    openIdeasPopup()
  }
}

function openIdeasPopup(): void {
  showMoreMenu.value = false
  showIdeasPopup.value = true
  if (!props.promptSuggestions?.length) {
    handleShuffleClick()
  }
  setTimeout(() => {
    document.addEventListener('mousedown', handleOutsideClick)
  }, 0)
}

function closeIdeasPopup(): void {
  showIdeasPopup.value = false
  document.removeEventListener('mousedown', handleOutsideClick)
}

function handleShuffleClick(): void {
  isShuffling.value = true
  emit('shuffleSuggestions')
  setTimeout(() => {
    isShuffling.value = false
  }, 1200)
}

function handleOutsideClick(event: MouseEvent): void {
  const target = event.target as Node | null
  if (!target) return
  if (ideasWrapperRef.value && !ideasWrapperRef.value.contains(target)) {
    closeIdeasPopup()
  }
}

function handleOutsideMore(event: MouseEvent): void {
  if (moreWrapperRef.value?.contains(event.target as Node | null)) return
  showMoreMenu.value = false
}

watch(showMoreMenu, (open) => {
  if (open) document.addEventListener('mousedown', handleOutsideMore)
  else document.removeEventListener('mousedown', handleOutsideMore)
})

function handleSelectSuggestion(suggestion: string): void {
  emit('selectSuggestion', suggestion)
  closeIdeasPopup()
  emit('used')
}

onBeforeUnmount(() => {
  document.removeEventListener('mousedown', handleOutsideMore)
  document.removeEventListener('mousedown', handleOutsideClick)
  if (bounceTimer !== null) window.clearTimeout(bounceTimer)
})
</script>

<template>
  <div class="dock-row relative">
    <FooterClock :game-time="props.gameTime || null" :clock-tick="props.clockTick" class="dock-side dock-side--left" />
    <div
      ref="dockRef"
      class="dock-shelf"
      :class="{ 'has-selection': dock.activeIndex.value !== null || showIdeasPopup }"
      @pointerenter="dock.onPointerEnter"
      @pointermove="dock.onPointerMove"
      @pointerleave="dock.onPointerLeave"
    >
      <div
        v-for="(item, idx) in dockItems"
        :key="item.id"
        data-dock-item
        class="dock-item"
        :class="{
          'is-selected': isCardSelected(idx),
          'is-neighbor': isCardNeighbor(idx),
        }"
        :style="itemStyle(idx, item.tint)"
      >
        <button
          type="button"
          class="dock-card"
          :class="{
            'is-selected': isCardSelected(idx),
            'is-glowing': item.glow,
            'is-bouncing': bouncingId === item.id,
          }"
          :title="item.title"
          :aria-label="item.title"
          @focus="dock.onItemFocus(idx)"
          @blur="dock.onItemBlur(idx)"
          @click="activate(item)"
        >
          <span class="dock-face">
            <img
              v-if="item.art"
              :src="item.art"
              class="dock-art"
              :class="{ 'is-portrait': item.portrait }"
              alt=""
              draggable="false"
              @error="item.id === 'hero' && onHeroArtError()"
            />
            <component :is="item.icon" class="dock-icon" :class="{ 'dock-icon--mobile': !!item.art }" />
            <span class="dock-vignette" aria-hidden="true"></span>
          </span>
          <span v-if="item.badge" class="dock-badge">{{ item.badge }}</span>
          <kbd v-if="slotKey(idx)" class="dock-key" aria-hidden="true">{{ slotKey(idx) }}</kbd>
        </button>
        <span class="dock-label" aria-hidden="true">
          <span class="dock-label-gem"></span>
          <span>{{ item.label }}</span>
          <span class="dock-label-gem"></span>
        </span>
        <span v-if="item.dot" class="dock-dot" aria-hidden="true"></span>
      </div>

      <!-- Phones and tablets: the remaining cards and the header's actions -->
      <div
        v-if="hasMore"
        ref="moreWrapperRef"
        data-dock-item
        class="dock-item dock-item--popup"
        :class="{ 'is-selected': isCardSelected(moreIndex), 'is-neighbor': isCardNeighbor(moreIndex) }"
        :style="itemStyle(moreIndex, '#94a3b8')"
      >
        <button
          type="button"
          class="dock-card"
          aria-haspopup="menu"
          aria-label="More"
          title="More"
          :aria-expanded="showMoreMenu"
          @click="showMoreMenu = !showMoreMenu"
        >
          <span class="dock-face"><Ellipsis class="dock-icon" /></span>
          <span v-if="moreHasNews" class="dock-news" aria-hidden="true"></span>
          <kbd v-if="slotKey(moreIndex)" class="dock-key" aria-hidden="true">{{ slotKey(moreIndex) }}</kbd>
        </button>
        <span v-if="!showMoreMenu" class="dock-label" aria-hidden="true">
          <span class="dock-label-gem"></span>
          <span>More</span>
          <span class="dock-label-gem"></span>
        </span>
        <Transition name="popup-slide">
          <DockMoreMenu v-if="showMoreMenu" :items="moreItems" :session-items="props.sessionItems ?? []" @select="onMoreSelect">
            <slot name="more-head" />
          </DockMoreMenu>
        </Transition>
      </div>

      <span class="dock-divider" aria-hidden="true">
        <span class="dock-divider-gem"></span>
      </span>

      <!-- Ideas card with the Action Ideas popup -->
      <div
        ref="ideasWrapperRef"
        data-dock-item
        class="dock-item dock-item--popup"
        :class="{
          'is-selected': isCardSelected(ideasIndex),
          'is-neighbor': isCardNeighbor(ideasIndex),
        }"
        :style="itemStyle(ideasIndex, '#fbbf24')"
      >
        <button
          type="button"
          class="dock-card dock-card--ideas"
          :class="{
            'is-selected': isCardSelected(ideasIndex),
            'is-active': showIdeasPopup,
            'is-bouncing': bouncingId === 'ideas',
          }"
          title="Prompt Suggestions & Ideas"
          aria-label="Prompt Suggestions & Ideas"
          :aria-expanded="showIdeasPopup"
          @focus="dock.onItemFocus(ideasIndex)"
          @blur="dock.onItemBlur(ideasIndex)"
          @click="toggleIdeasPopup"
        >
          <span class="dock-face">
            <img :src="ideasArt" class="dock-art" alt="" draggable="false" />
            <Sparkles class="dock-icon dock-icon--mobile" />
            <span class="dock-vignette" aria-hidden="true"></span>
          </span>
          <span v-if="ideasCount" class="dock-badge">{{ ideasCount }}</span>
          <kbd v-if="slotKey(ideasIndex)" class="dock-key" aria-hidden="true">{{ slotKey(ideasIndex) }}</kbd>
        </button>
        <span v-if="!showIdeasPopup" class="dock-label" aria-hidden="true">
          <span class="dock-label-gem"></span>
          <span>Ideas</span>
          <span class="dock-label-gem"></span>
        </span>

        <Transition name="popup-slide">
          <DockIdeasPopup
            v-if="showIdeasPopup"
            :suggestions="props.promptSuggestions"
            :is-shuffling="isShuffling"
            @shuffle="handleShuffleClick"
            @close="closeIdeasPopup"
            @select="handleSelectSuggestion"
          />
        </Transition>
      </div>
    </div>
    <FooterXp :exp="props.exp || 0" class="dock-side dock-side--right" />
  </div>
</template>

<style scoped>
/* ── Row: clock | cards | XP ───────────────────────────────────────────── */
.dock-row {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  column-gap: clamp(0.65rem, 2vw, 2.25rem);
  padding: clamp(0.45rem, 1.3dvh, 1rem) clamp(0.5rem, 2vw, 1.25rem) clamp(0.3rem, 0.8dvh, 0.55rem);
}

.dock-row > .dock-shelf {
  grid-column: 2;
}

.dock-side--left {
  grid-column: 1;
  justify-self: end;
  transform-origin: right center;
}

.dock-side--right {
  grid-column: 3;
  justify-self: start;
  transform-origin: left center;
}

/* Medium screens: compact the side ornaments slightly so the full-sized card hand fits comfortably. */
@media (max-width: 1279px) {
  .dock-side {
    transform: scale(0.88);
  }
}

/* Narrow or very short screens: header already displays clock and XP; give the cards the full row. */
@media (max-width: 1023px), (max-height: 580px) {
  .dock-row {
    grid-template-columns: 1fr;
    justify-items: center;
  }

  .dock-row > .dock-shelf {
    grid-column: 1;
  }

  .dock-side {
    display: none;
  }
}

/* ── Sculpted Card Shelf ───────────────────────────────────────────────── */
.dock-shelf {
  /*
   * Base card width (2:3 aspect ratio -> height is 1.5x).
   * Generous size on standard/wide desktop screens (~64px–68px wide at rest, ~115px when selected)
   * while scaling down smoothly on smaller laptop, tablet, and mobile viewports.
   */
  --dock-base: clamp(36px, min(5.4vw, 9.2dvh), 68px);
  --dock-pad-y: calc(var(--dock-base) * 0.14);
  --dock-pad-x: calc(var(--dock-base) * 0.36);
  --dock-tray: color-mix(in srgb, var(--tw-panel-bg, #0f172a) 48%, #04050a);
  position: relative;
  isolation: isolate;
  display: inline-flex;
  align-items: flex-end;
  justify-content: center;
  gap: calc(var(--dock-base) * 0.13);
  height: calc(var(--dock-base) * 1.5 + var(--dock-pad-y) * 2);
  padding: var(--dock-pad-y) var(--dock-pad-x);
  max-width: 100%;
}

@media (max-width: 1023px) {
  .dock-shelf {
    --dock-base: clamp(38px, min(8.6vw, 8.8dvh), 60px);
  }
}

/* Mobile view: compact, permanently visible horizontal row of action buttons. */
@media (max-width: 767px), (max-height: 480px) {
  .dock-row {
    padding: 0.35rem 0.5rem 0.15rem;
  }

  .dock-shelf {
    --dock-base: clamp(32px, 9.8vw, 40px);
    height: auto;
    align-items: center;
    gap: clamp(0.28rem, 1.4vw, 0.5rem);
    padding: 0.3rem 0.55rem;
  }

  .dock-row .dock-shelf::before {
    inset: 0;
    border-radius: 0.85rem;
  }

  .dock-shelf::after {
    display: none;
  }

  .dock-divider {
    height: 1.35rem;
    margin-inline: 0.1rem;
  }

  .dock-divider-gem {
    width: 4px;
    height: 4px;
  }
}

/* Phones: six finger-sized buttons; their popups open over the whole bar. */
@media (max-width: 639px) {
  .dock-shelf {
    --dock-base: 44px;
    width: 100%;
    justify-content: space-between;
    gap: 0;
  }
}

@media (max-width: 639px), (max-height: 480px) {
  .dock-item.dock-item--popup {
    position: static;
  }
}

.dock-news {
  position: absolute;
  top: -3px;
  right: -3px;
  width: 9px;
  height: 9px;
  border-radius: 9999px;
  background: #fbbf24;
  box-shadow: 0 0 0 1.5px #090a0f;
}

/* The sculpted obsidian-and-brass cradle the cards stand in. */
.dock-shelf::before {
  content: '';
  position: absolute;
  inset: 44% 0 0;
  z-index: -1;
  border-radius: calc(var(--dock-base) * 0.34);
  border: 1px solid color-mix(in srgb, var(--tw-accent, #f59e0b) 32%, rgba(255, 255, 255, 0.08));
  background:
    radial-gradient(65% 130% at 50% 0%, color-mix(in srgb, var(--tw-accent, #f59e0b) 22%, transparent), transparent 72%),
    linear-gradient(
      180deg,
      color-mix(in srgb, var(--dock-tray) 68%, rgba(30, 41, 59, 0.5)),
      color-mix(in srgb, var(--dock-tray) 94%, #020305)
    );
  box-shadow:
    inset 0 1px 0 color-mix(in srgb, var(--tw-accent, #f59e0b) 42%, rgba(255, 255, 255, 0.2)),
    inset 0 -1px 0 rgba(0, 0, 0, 0.7),
    0 20px 38px -14px rgba(0, 0, 0, 0.88),
    0 0 24px -8px color-mix(in srgb, var(--tw-accent, #f59e0b) 18%, transparent);
  backdrop-filter: blur(12px) saturate(1.25);
  transition: border-color 0.25s ease, box-shadow 0.25s ease;
}

.dock-shelf.has-selection::before {
  border-color: color-mix(in srgb, var(--tw-accent, #f59e0b) 48%, rgba(255, 255, 255, 0.14));
  box-shadow:
    inset 0 1px 0 color-mix(in srgb, var(--tw-accent, #f59e0b) 55%, rgba(255, 255, 255, 0.25)),
    inset 0 -1px 0 rgba(0, 0, 0, 0.75),
    0 22px 44px -12px rgba(0, 0, 0, 0.92),
    0 0 32px -6px color-mix(in srgb, var(--tw-accent, #f59e0b) 28%, transparent);
}

/* Invisible upper hover cushion so diagonal pointer movement between raised cards stays in the dock. */
.dock-shelf::after {
  content: '';
  position: absolute;
  inset: calc(var(--dock-base) * -0.95) 0 100%;
  pointer-events: auto;
}

/* Ornamental gilded divider with central diamond gem between the deck and Ideas. */
.dock-divider {
  position: relative;
  align-self: center;
  width: 1px;
  height: 58%;
  margin-inline: calc(var(--dock-base) * 0.08);
  background: linear-gradient(
    180deg,
    transparent,
    color-mix(in srgb, var(--tw-accent, #f59e0b) 65%, rgba(255, 255, 255, 0.2)) 50%,
    transparent
  );
  flex-shrink: 0;
}

.dock-divider-gem {
  position: absolute;
  top: 50%;
  left: 50%;
  width: 5px;
  height: 5px;
  background: color-mix(in srgb, var(--tw-accent, #f59e0b) 85%, #ffffff);
  transform: translate(-50%, -50%) rotate(45deg);
  box-shadow: 0 0 6px color-mix(in srgb, var(--tw-accent, #f59e0b) 80%, transparent);
}

/* ── Animations ────────────────────────────────────────────────────────── */
.dock-card.is-glowing {
  animation: dock-glow 1.6s ease-in-out infinite;
}

.dock-card.is-bouncing {
  animation: dock-bounce 0.6s cubic-bezier(0.28, 0.84, 0.42, 1);
}

@keyframes dock-glow {
  0%,
  100% {
    box-shadow: 0 0 0 0 color-mix(in srgb, var(--tint) 55%, transparent), 0 8px 18px -10px rgba(0, 0, 0, 0.8);
  }
  50% {
    box-shadow: 0 0 0 6px color-mix(in srgb, var(--tint) 0%, transparent), 0 0 24px -2px color-mix(in srgb, var(--tint) 75%, transparent);
  }
}

@keyframes dock-bounce {
  0% { transform: translateY(var(--drop, 0)) rotate(var(--rot, 0deg)); }
  30% { transform: translateY(calc(var(--card-w) * -0.34)) rotate(0deg) scale(1.05); }
  55% { transform: translateY(0) rotate(0deg) scale(0.97, 1.03); }
  75% { transform: translateY(calc(var(--card-w) * -0.12)) rotate(0deg); }
  100% { transform: translateY(var(--drop, 0)) rotate(var(--rot, 0deg)); }
}

.popup-slide-enter-active,
.popup-slide-leave-active {
  transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1);
}

.popup-slide-enter-from,
.popup-slide-leave-to {
  opacity: 0;
  transform: translateY(10px) scale(0.96);
}
</style>

<style scoped src="./dockCards.css"></style>
