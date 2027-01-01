<script setup lang="ts">
/**
 * ActionBarReveal — shows the action bar (default slot) above the chat input on demand.
 *
 * With a mouse the bar slides in while the pointer is anywhere between the footer's top edge and
 * the input field. Its key (see actionMenuKeys) pins it open or puts it away, and digits pick a
 * card while it is shown. Touch devices and small windows always show it.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { isTypingTarget } from '@/composables/useGameHub'
import { resolveActionMenuKey, type ActionMenuKey } from './actionMenuKeys'

const props = defineProps<{
  /** Another layer (fight, cut-scene, dialog, ...) owns the keyboard. */
  blocked?: boolean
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
    :class="{ 'is-pinned': pinned, 'is-hovered': hovered }"
    @pointerenter="onPointerEnter"
    @pointerleave="onPointerLeave"
  >
    <slot />
  </div>
</template>

<style scoped>
/* Above the speech controls (z-30): a magnified card rises past the footer's top edge. */
.tw-action-reveal {
  /* The input bar's top padding (p-4 in ImmersiveInputBar) belongs to the hover area. */
  --reveal-reach: 1rem;
  position: relative;
  z-index: 40;
  display: grid;
  grid-template-rows: 0fr;
  opacity: 0;
  transition: grid-template-rows 0.2s ease, opacity 0.2s ease;
}

.tw-action-reveal > :deep(*) {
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

.tw-action-reveal.is-pinned,
.tw-action-reveal.is-hovered,
.tw-action-reveal:has(:focus-visible) {
  grid-template-rows: 1fr;
  opacity: 1;
}

/* A pointer that only crosses the strip on its way to the input does not open the bar. */
.tw-action-reveal.is-hovered:not(.is-pinned) {
  --reveal-delay: 220ms;
  transition-delay: var(--reveal-delay);
}

/* Revealed: let upward popovers (ideas) overflow the bar. */
.tw-action-reveal.is-pinned > :deep(*),
.tw-action-reveal.is-hovered > :deep(*),
.tw-action-reveal:has(:focus-visible) > :deep(*) {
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

/* Mobile viewports and touch devices keep the compact action button row permanently visible. */
@media (max-width: 767px), (hover: none), (pointer: coarse) {
  .tw-action-reveal {
    grid-template-rows: 1fr;
    opacity: 1;
  }

  .tw-action-reveal::before {
    content: none;
  }

  .tw-action-reveal > :deep(*) {
    overflow: visible;
  }

  .tw-action-reveal :deep(.dock-item) {
    animation: none !important;
  }
}
</style>
