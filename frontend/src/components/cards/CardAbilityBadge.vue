<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, useId } from 'vue'
import { Info } from 'lucide-vue-next'
import CardDice from '@/components/cards/CardDice.vue'
import type { DiceNeed } from '@/utils/diceNeed'

export type AbilityBadgeTone = 'info' | 'ai' | 'neutral'

withDefaults(
  defineProps<{
    label: string
    /** Dice to show before the label. */
    need?: DiceNeed | null
    title: string
    description: string
    details?: string[]
    tone?: AbilityBadgeTone
  }>(),
  {
    need: null,
    details: () => [],
    tone: 'neutral',
  },
)

const TONE_CLASS: Record<AbilityBadgeTone, string> = {
  neutral: 'bg-wb-raised text-wb-body border-wb-line hover:border-wb-line-strong',
  info: 'bg-wb-info-soft text-wb-info-text border-wb-info/30 hover:border-wb-info/60',
  ai: 'bg-wb-ai-soft text-wb-ai-text border-wb-ai/30 hover:border-wb-ai/60',
}

const POPUP_WIDTH = 256
const VIEWPORT_PAD = 12
const GAP = 8

const triggerEl = ref<HTMLElement | null>(null)
const popupEl = ref<HTMLElement | null>(null)
const open = ref(false)
const popupStyle = ref<{ left: string; top: string }>({ left: '0px', top: '0px' })
const tooltipId = `ability-tip-${useId()}`

async function positionPopup(): Promise<void> {
  await nextTick()
  const trigger = triggerEl.value
  const popup = popupEl.value
  if (!trigger || !popup) return

  const rect = trigger.getBoundingClientRect()
  const popupHeight = popup.offsetHeight || 96
  const maxLeft = Math.max(VIEWPORT_PAD, window.innerWidth - POPUP_WIDTH - VIEWPORT_PAD)
  const centeredLeft = rect.left + rect.width / 2 - POPUP_WIDTH / 2
  const left = Math.min(Math.max(centeredLeft, VIEWPORT_PAD), maxLeft)

  const fitsAbove = rect.top - popupHeight - GAP >= VIEWPORT_PAD
  const top = fitsAbove
    ? rect.top - popupHeight - GAP
    : Math.min(window.innerHeight - popupHeight - VIEWPORT_PAD, rect.bottom + GAP)

  popupStyle.value = {
    left: `${Math.round(left)}px`,
    top: `${Math.round(Math.max(VIEWPORT_PAD, top))}px`,
  }
}

function show(): void {
  if (open.value) return
  open.value = true
  void positionPopup()
}

function hide(): void {
  open.value = false
}

onBeforeUnmount(() => {
  open.value = false
})
</script>

<template>
  <span
    ref="triggerEl"
    tabindex="0"
    :aria-describedby="open ? tooltipId : undefined"
    class="inline-flex items-center gap-1.5 rounded-md border px-2 py-1 wb-hint font-medium cursor-help transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
    :class="TONE_CLASS[tone]"
    @mouseenter="show"
    @mouseleave="hide"
    @focus="show"
    @blur="hide"
  >
    <CardDice v-if="need" :need="need" />
    <span>{{ label }}</span>
    <Info class="w-3 h-3 shrink-0 opacity-75" aria-hidden="true" />
  </span>

  <Teleport to="body">
    <div
      v-if="open"
      :id="tooltipId"
      ref="popupEl"
      role="tooltip"
      class="fixed z-[300] pointer-events-none w-64 rounded-xl border border-wb-line-strong bg-wb-overlay p-3 shadow-wb-float font-wb"
      :style="popupStyle"
    >
      <div class="wb-subheading text-wb-strong mb-1">{{ title }}</div>
      <p class="wb-body text-wb-body leading-snug">{{ description }}</p>
      <ul v-if="details.length > 0" class="mt-2 pt-2 border-t border-wb-line space-y-1">
        <li v-for="(detail, idx) in details" :key="idx" class="wb-hint text-wb-muted leading-snug">
          {{ detail }}
        </li>
      </ul>
    </div>
  </Teleport>
</template>
