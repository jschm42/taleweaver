<script setup lang="ts">
import { ref, watch } from 'vue'
import { Flame, Info } from 'lucide-vue-next'
import type { CardDefinition } from '@/types/cards'
import CardDice from '@/components/cards/CardDice.vue'
import CardRulesText from '@/components/cards/CardRulesText.vue'
import { renderDicePrice } from '@/utils/cardRulesClient'
import { priceNeed } from '@/utils/diceNeed'
import type { PileSizes } from '@/utils/discardScaling'
import { innerRarityFrame, RARITY_HAND_BORDER } from '@/utils/duelCardFrame'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'
import DuelCardHoverPreview from './DuelCardHoverPreview.vue'

/** The player's hand; pointing at a card opens a larger preview above it. */
const PREVIEW_WIDTH = 232
const PREVIEW_GAP = 10

const props = defineProps<{
  hand: CardDefinition[]
  /** Hand positions of the cards that can be played now. */
  playable: number[]
  locked: boolean
  selectedIndex: number | null
  piles: PileSizes
}>()

const emit = defineEmits<{
  select: [index: number, card: CardDefinition]
  inspect: [card: CardDefinition]
}>()

const hover = ref<{ card: CardDefinition; left: number; bottom: number } | null>(null)

// A played card leaves the hand without a pointerleave event.
watch(
  () => props.hand,
  () => {
    hover.value = null
  },
)

function cardArtUrl(raw: string | null | undefined): string | null {
  return raw && hasRenderableImagePath(raw) ? getImageUrl(raw) : null
}

function onEnter(card: CardDefinition, event: PointerEvent): void {
  if (event.pointerType === 'touch') return
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  const centered = rect.left + rect.width / 2 - PREVIEW_WIDTH / 2
  const maxLeft = window.innerWidth - PREVIEW_WIDTH - PREVIEW_GAP
  hover.value = {
    card,
    left: Math.max(PREVIEW_GAP, Math.min(centered, maxLeft)),
    bottom: window.innerHeight - rect.top + PREVIEW_GAP,
  }
}

function playLabel(card: CardDefinition): string {
  const dice = card.dice_price ? ` and ${renderDicePrice(card.dice_price)}` : ''
  return `Play ${card.name} (${card.cost} Ember${dice})`
}

function select(index: number, card: CardDefinition): void {
  // The preview would cover the board, where the next choice may wait.
  hover.value = null
  emit('select', index, card)
}

function inspect(card: CardDefinition): void {
  hover.value = null
  emit('inspect', card)
}
</script>

<template>
  <div class="flex min-w-0 flex-1 gap-2 overflow-x-auto pt-1" @scroll.passive="hover = null">
    <div
      v-for="(card, idx) in hand"
      :key="`${card.id}-${idx}`"
      class="w-[132px] aspect-[2/3] shrink-0 tw-duel-hand-card relative overflow-hidden transition-all"
      :class="[
        selectedIndex === idx
          ? 'border-2 border-emerald-400 -translate-y-1 ring-2 ring-emerald-400/60'
          : !locked && playable.includes(idx)
            ? `${RARITY_HAND_BORDER[card.rarity]} hover:-translate-y-1`
            : `${RARITY_HAND_BORDER[card.rarity]} is-unplayable`,
      ]"
      @pointerenter="onEnter(card, $event)"
      @pointerleave="hover = null"
      @contextmenu.prevent="inspect(card)"
    >
      <button
        type="button"
        class="absolute inset-0 w-full h-full text-left disabled:cursor-not-allowed cursor-pointer"
        :disabled="locked || !playable.includes(idx)"
        :aria-label="playLabel(card)"
        @click="select(idx, card)"
      >
        <img
          v-if="cardArtUrl(card.image_url)"
          :src="cardArtUrl(card.image_url)!"
          :alt="card.name"
          class="absolute inset-0 w-full h-full object-cover object-top"
        />
        <span
          v-if="innerRarityFrame(card.rarity)"
          class="pointer-events-none absolute inset-1 rounded-lg border"
          :class="innerRarityFrame(card.rarity)"
          aria-hidden="true"
        />
        <div class="absolute inset-x-0 bottom-0 flex flex-col gap-0.5 bg-gradient-to-t from-slate-950 via-slate-950/90 to-transparent px-2 pb-2 pt-12">
          <span class="text-xs font-bold text-white leading-tight truncate">{{ card.name }}</span>
          <p class="text-[10px] text-slate-300 leading-snug line-clamp-2 tw-duel-hand-rules">
            <CardRulesText :card="card" />
          </p>
          <div class="flex items-center justify-between text-[11px] pt-1 mt-0.5 border-t border-white/15">
            <span class="text-slate-400 text-[10px]">
              {{ card.kind === 'SEAL' ? (card.duration ? `${card.duration}t` : 'Perm.') : '' }}
            </span>
            <span v-if="card.kind === 'FIGHTER'" class="font-bold text-slate-100">
              {{ card.might }} / {{ card.endurance }}
            </span>
          </div>
        </div>
      </button>
      <div class="pointer-events-none absolute inset-x-0 top-0 flex items-start justify-between gap-1 bg-gradient-to-b from-slate-950/85 via-slate-950/40 to-transparent px-2 pt-1.5 pb-4">
        <div class="pointer-events-auto flex items-center gap-1 min-w-0">
          <span class="text-[10px] font-semibold uppercase text-slate-200 tw-duel-hand-kind">{{ card.kind }}</span>
          <button
            type="button"
            class="tw-duel-hand-info inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-slate-950/75 text-slate-300 hover:bg-slate-800 hover:text-white transition-colors"
            aria-label="Inspect card details"
            title="Inspect card details"
            @click.stop="inspect(card)"
          >
            <Info class="w-3 h-3" />
          </button>
        </div>
        <div class="flex shrink-0 flex-col items-end gap-0.5 text-[11px] font-bold">
          <span class="inline-flex items-center gap-0.5 rounded bg-slate-950/85 border border-amber-300/35 px-1.5 py-0.5 text-amber-300">
            <Flame class="w-3 h-3" />{{ card.cost }}
          </span>
          <span
            v-if="card.dice_price"
            class="inline-flex items-center gap-0.5 rounded bg-slate-950/85 border border-rose-300/50 px-1.5 py-0.5 text-rose-200"
          >
            <CardDice :need="priceNeed(card.dice_price)" />
          </span>
        </div>
      </div>
    </div>
    <DuelCardHoverPreview
      v-if="hover"
      :card="hover.card"
      :fighter="null"
      :piles="piles"
      :position="{ left: `${hover.left}px`, bottom: `${hover.bottom}px` }"
    />
  </div>
</template>
