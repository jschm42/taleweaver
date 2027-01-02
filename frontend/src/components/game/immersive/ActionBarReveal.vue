<script setup lang="ts">
/**
 * ActionBarReveal — shows the action bar (default slot) above the chat input on demand.
 *
 * With a mouse the bar slides in while the pointer is anywhere between the footer's top edge and
 * the input field. Its key (see actionMenuKeys) pins it open or puts it away, and digits pick a
 * card while it is shown. On touch devices a handle on its top edge puts it away and brings it
 * back (tap or swipe, remembered on the device). Small windows with a mouse always show it.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ChevronDown, ChevronUp } from 'lucide-vue-next'
import { isTypingTarget } from '@/composables/useGameHub'
import { useMediaQuery } from '@/composables/useMediaQuery'
import { useVerticalSwipe } from '@/composables/useVerticalSwipe'
import { useTouchInput } from '@/composables/useViewport'
import { isTouchDockHidden, setTouchDockHidden } from '@/store/layout'
import { resolveActionMenuKey, type ActionMenuKey } from './actionMenuKeys'

const props = defineProps<{
  /** Another layer (fight, cut-scene, dialog, ...) owns the keyboard. */
  blocked?: boolean
  /** A card has something new: the handle shows a dot while the bar is put away. */
  hasNews?: boolean
}>()

const emit = defineEmits<{
  selectSlot: [index: number]
  /** The bar was put away: close what it had opened. */
  hidden: []
}>()

const rootRef = ref<HTMLElement | null>(null)
const pinned = ref(false)
const pointerInside = ref(false)
/** Hidden with the key although the mouse is still there; lasts until the mouse leaves. */
const dismissed = ref(false)
const hovered = computed((): boolean => pointerInside.value && !dismissed.value)

function onPointerEnter(event: PointerEvent): void {
  if (event.pointerType !== 'touch') pointerInside.value = true
}

function onPointerLeave(): void {
  pointerInside.value = false
  dismissed.value = false
}

function hide(): void {
  pinned.value = false
  dismissed.value = pointerInside.value
  const focused = document.activeElement
  if (focused instanceof HTMLElement && rootRef.value?.contains(focused)) focused.blur()
  emit('hidden')
}

function toggle(): void {
  if (pinned.value || hovered.value) {
    hide()
    return
  }
  dismissed.value = false
  pinned.value = true
}

// --- Touch: the handle ---
const isTouchInput = useTouchInput()
/** Here the bar stands beside the input (see ImmersiveGameView), so hiding it would gain nothing. */
const isFlat = useMediaQuery('(max-height: 480px)')
const hasHandle = computed((): boolean => isTouchInput.value && !isFlat.value)
const isCollapsed = computed((): boolean => hasHandle.value && isTouchDockHidden.value && !pinned.value)

function showByTouch(): void {
  setTouchDockHidden(false)
}

function hideByTouch(): void {
  setTouchDockHidden(true)
  hide()
}

function onHandleClick(): void {
  if (isCollapsed.value) showByTouch()
  else hideByTouch()
}

const swipe = useVerticalSwipe({ onUp: showByTouch, onDown: hideByTouch, ignore: '.dock-more, .ideas-popup' })
const swipeListeners = computed(() => (hasHandle.value ? swipe : {}))

function run(action: ActionMenuKey): void {
  if (action.type === 'toggle') toggle()
  else if (action.type === 'slot') emit('selectSlot', action.index)
  else hide()
}

function onKeydown(event: KeyboardEvent): void {
  if (event.defaultPrevented || props.blocked) return
  const action = resolveActionMenuKey(event, {
    pinned: pinned.value,
    hovered: hovered.value,
    typing: isTypingTarget(event.target),
  })
  if (!action || document.querySelector('[aria-modal="true"]')) return
  run(action)
  if (action.type === 'typed') return
  event.preventDefault()
  event.stopImmediatePropagation()
}

function onPointerDown(event: PointerEvent): void {
  if (pinned.value && !rootRef.value?.contains(event.target as Node | null)) hide()
}

watch(
  () => props.blocked,
  (blocked) => {
    if (blocked && pinned.value) hide()
  },
)

// Before the children mount: the shown bar gets the digits ahead of a choice dialog in the feed.
window.addEventListener('keydown', onKeydown, { capture: true })
onMounted(() => document.addEventListener('pointerdown', onPointerDown))
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown, { capture: true })
  document.removeEventListener('pointerdown', onPointerDown)
})

defineExpose({
  /** A card was used: a bar opened with the key goes away, one under the mouse stays. */
  release: () => {
    pinned.value = false
  },
})
</script>

<template>
  <div
    ref="rootRef"
    class="tw-action-reveal"
    :class="{ 'is-pinned': pinned, 'is-hovered': hovered, 'has-handle': hasHandle, 'is-collapsed': isCollapsed }"
    @pointerenter="onPointerEnter"
    @pointerleave="onPointerLeave"
    v-on="swipeListeners"
  >
    <button
      v-if="hasHandle"
      type="button"
      class="reveal-handle"
      :aria-expanded="!isCollapsed"
      :aria-label="isCollapsed ? 'Show action bar' : 'Hide action bar'"
      @click="onHandleClick"
    >
      <span class="reveal-grip">
        <component :is="isCollapsed ? ChevronUp : ChevronDown" class="h-4 w-4" aria-hidden="true" />
        <span v-if="isCollapsed && props.hasNews" class="reveal-news" aria-hidden="true"></span>
      </span>
    </button>
    <div class="reveal-body">
      <slot />
    </div>
  </div>
</template>

<style scoped>
/* Above the speech controls (z-30): a magnified card rises past the footer's top edge. */
.tw-action-reveal {
  /* The input bar's top padding (p-4 in ImmersiveInputBar) belongs to the hover area. */
  --reveal-reach: 1rem;
  position: relative;
  z-index: 40;
}

.reveal-body {
  display: grid;
  grid-template-rows: 0fr;
  opacity: 0;
  transition: grid-template-rows 0.2s ease, opacity 0.2s ease;
}

.reveal-body > :deep(*) {
  min-height: 0;
  overflow: hidden;
}

/* The whole strip between the footer's top edge and the chat input is the hover target, also
   while the bar is shown, so it does not close again under a resting pointer. */
.tw-action-reveal::before {
  content: '';
  position: absolute;
  inset: 0 0 calc(var(--reveal-reach) * -1);
}

.is-pinned > .reveal-body,
.is-hovered > .reveal-body,
.reveal-body:has(:focus-visible) {
  grid-template-rows: 1fr;
  opacity: 1;
}

/* A pointer that only crosses the strip on its way to the input does not open the bar. */
.tw-action-reveal.is-hovered:not(.is-pinned) {
  --reveal-delay: 220ms;
}

.is-hovered:not(.is-pinned) > .reveal-body {
  transition-delay: var(--reveal-delay);
}

/* Revealed: let upward popovers (ideas) overflow the bar. */
.is-pinned > .reveal-body > :deep(*),
.is-hovered > .reveal-body > :deep(*),
.reveal-body:has(:focus-visible) > :deep(*) {
  overflow: visible;
}

/* The digits are shown while they work (see resolveActionMenuKey). */
.tw-action-reveal.is-pinned :deep(.dock-key),
.tw-action-reveal.is-hovered :deep(.dock-key) {
  opacity: 1;
}

.tw-action-reveal:not(.is-pinned):has(~ .tw-input-bar input:focus) :deep(.dock-key) {
  opacity: 0;
}

/* Each reveal lets the dock cards rise in one after another. */
.tw-action-reveal.is-pinned :deep(.dock-item),
.tw-action-reveal.is-hovered :deep(.dock-item) {
  animation: tw-dock-rise 0.42s cubic-bezier(0.34, 1.56, 0.64, 1) both;
  animation-delay: calc(var(--reveal-delay, 0ms) + var(--i, 0) * 35ms);
}

@keyframes tw-dock-rise {
  from {
    opacity: 0;
    transform: translateY(16px) scale(0.85);
  }
  to {
    opacity: 1;
    transform: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .tw-action-reveal :deep(.dock-item) {
    animation: none !important;
  }
}

/* ── Touch handle ──────────────────────────────────────────────────────── */
.tw-action-reveal.has-handle {
  touch-action: none;
}

.reveal-handle {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 1.5rem;
  color: color-mix(in srgb, var(--tw-accent, #f59e0b) 70%, #e2e8f0);
}

/* A finger needs more than the visible strip: it also reaches over the story's lower edge. */
.reveal-handle::before {
  content: '';
  position: absolute;
  inset: -0.75rem 25% 0;
}

.reveal-grip {
  position: relative;
  display: grid;
  place-items: center;
  width: 4.5rem;
  height: 1.125rem;
  border: 1px solid color-mix(in srgb, var(--tw-accent, #f59e0b) 65%, transparent);
  border-radius: 9999px;
  background: rgb(2 6 23 / 0.7);
}

.reveal-handle:active .reveal-grip {
  background: color-mix(in srgb, var(--tw-accent, #f59e0b) 30%, #020617);
}

.reveal-news {
  position: absolute;
  top: -3px;
  right: 2px;
  width: 9px;
  height: 9px;
  border-radius: 9999px;
  background: #fbbf24;
}

.has-handle > .reveal-body > :deep(.dock-row) {
  padding-top: 0;
}

/* The dock's hover cushion would lie over the handle; fingers do not need it. */
.has-handle > .reveal-body :deep(.dock-shelf::after) {
  display: none;
}

.is-collapsed > .reveal-body:not(:has(:focus-visible)) > :deep(.dock-row) {
  padding-bottom: 0;
}

/* Touch devices and small windows show the bar unless it was put away with the handle. */
@media (max-width: 767px), (hover: none), (pointer: coarse) {
  .tw-action-reveal:not(.is-collapsed) > .reveal-body {
    grid-template-rows: 1fr;
    opacity: 1;
  }

  .tw-action-reveal::before {
    content: none;
  }

  .tw-action-reveal:not(.is-collapsed) > .reveal-body > :deep(*) {
    overflow: visible;
  }

  .tw-action-reveal :deep(.dock-item) {
    animation: none !important;
  }
}
</style>
