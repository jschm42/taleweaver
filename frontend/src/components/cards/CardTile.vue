<script setup lang="ts">
import { computed } from 'vue'
import { Bookmark, Flame, Shield, Sparkles, Swords, Wand2 } from 'lucide-vue-next'
import type { CardDefinition } from '@/types/cards'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'
import { evaluateCardBudget } from '@/utils/cardRulesClient'
import { formatAgeRating } from '@/utils/contentRating'
import { priceNeed } from '@/utils/diceNeed'
import CardDice from '@/components/cards/CardDice.vue'
import CardRulesText from '@/components/cards/CardRulesText.vue'
import PowerBadge from '@/components/cards/PowerBadge.vue'
import UiBadge, { type BadgeTone } from '@/components/ui/UiBadge.vue'

const props = withDefaults(
  defineProps<{
    card: CardDefinition
    size?: 'sm' | 'md' | 'lg'
    interactive?: boolean
    /** A newer release is in one of the card sources. */
    updateAvailable?: boolean
  }>(),
  { size: 'md', interactive: true },
)

const RARITY_TONE: Record<string, BadgeTone> = {
  COMMON: 'neutral',
  UNCOMMON: 'info',
  RARE: 'ai',
  LEGENDARY: 'warn',
}

const RARITY_BORDER: Record<CardDefinition['rarity'], string> = {
  COMMON: 'border border-wb-line-strong',
  UNCOMMON: 'border-2 border-wb-info/75 ring-1 ring-inset ring-wb-info/25',
  RARE: 'border-2 border-wb-ai/85 ring-1 ring-inset ring-wb-ai/35',
  LEGENDARY: 'border-2 border-wb-warn ring-2 ring-inset ring-wb-warn/45 shadow-md',
}

const RARITY_HOVER_BORDER: Record<CardDefinition['rarity'], string> = {
  COMMON: 'hover:border-wb-muted',
  UNCOMMON: 'hover:border-wb-info',
  RARE: 'hover:border-wb-ai',
  LEGENDARY: 'hover:border-wb-warn-text',
}

const innerFrameClass = computed(() => {
  if (props.card.rarity === 'LEGENDARY') return 'border-wb-warn/45'
  if (props.card.rarity === 'RARE') return 'border-wb-ai/30'
  return ''
})

const rarityLabel = computed(
  () => props.card.rarity.charAt(0) + props.card.rarity.slice(1).toLowerCase(),
)

const power = computed(() => evaluateCardBudget(props.card).power)

const artUrl = computed(() => {
  const raw = props.card.image_url
  return raw && hasRenderableImagePath(raw) ? getImageUrl(raw) : ''
})

const kindIcon = computed(() => {
  if (props.card.kind === 'TRICK') return Wand2
  if (props.card.kind === 'SEAL') return Bookmark
  return Swords
})

const kindLabel = computed(() => {
  if (props.card.kind === 'TRICK') return 'Trick'
  if (props.card.kind === 'SEAL') return 'Seal'
  return 'Fighter'
})

const topPadClass = computed(() => {
  if (props.size === 'sm') return 'px-2 pt-2 pb-6'
  if (props.size === 'lg') return 'px-4 pt-3.5 pb-10'
  return 'px-3 pt-2.5 pb-8'
})

const bottomPadClass = computed(() => {
  if (props.size === 'sm') return 'px-2.5 pb-2.5 pt-14 gap-1'
  if (props.size === 'lg') return 'px-4 pb-4 pt-24 gap-2'
  return 'px-3 pb-3 pt-20 gap-1.5'
})

const visibleKeywords = computed(() =>
  props.size === 'sm' ? props.card.keywords.slice(0, 2) : props.card.keywords,
)

function formatKeyword(raw: string): string {
  const [name, value] = raw.split(':', 2)
  const title = name.charAt(0).toUpperCase() + name.slice(1).toLowerCase()
  return value ? `${title} ${value}` : title
}
</script>

<template>
  <div
    class="group relative aspect-[2/3] w-full overflow-hidden rounded-xl bg-wb-raised text-left transition-colors"
    :class="[
      RARITY_BORDER[card.rarity],
      interactive
        ? `cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent ${RARITY_HOVER_BORDER[card.rarity]}`
        : '',
    ]"
  >
    <img
      v-if="artUrl"
      :src="artUrl"
      :alt="card.name"
      loading="lazy"
      class="absolute inset-0 h-full w-full object-cover object-top transition-transform duration-300"
      :class="interactive ? 'group-hover:scale-105' : ''"
    />
    <span v-else class="absolute inset-0 flex items-start justify-center pt-[28%]">
      <Sparkles class="h-10 w-10 text-wb-faint" />
    </span>
    <span
      v-if="innerFrameClass"
      class="pointer-events-none absolute inset-1 rounded-xl border"
      :class="innerFrameClass"
      aria-hidden="true"
    />

    <div
      class="wb-on-image absolute inset-x-0 top-0 flex items-start justify-between gap-2 bg-gradient-to-b from-wb-canvas/80 via-wb-canvas/35 to-transparent"
      :class="topPadClass"
    >
      <div class="flex items-center gap-1 text-wb-strong wb-hint">
        <component :is="kindIcon" class="w-3.5 h-3.5 shrink-0" />
        <span>{{ kindLabel }}</span>
        <UiBadge v-if="size !== 'sm' && card.age_rating != null" class="ml-1">
          {{ formatAgeRating(card.age_rating) }}
        </UiBadge>
      </div>
      <UiBadge v-if="updateAvailable" tone="info" class="ml-auto">Update</UiBadge>
      <span
        v-if="card.dice_price"
        class="ml-auto inline-flex items-center gap-0.5 rounded-md border border-wb-line bg-wb-canvas/85 text-wb-strong px-2 py-0.5 wb-label shrink-0"
      >
        <CardDice :need="priceNeed(card.dice_price)" />
      </span>
      <span
        class="inline-flex items-center gap-0.5 rounded-md border border-wb-line bg-wb-canvas/85 text-wb-accent px-2 py-0.5 wb-label shrink-0"
        aria-label="Ember cost"
      >
        <Flame class="w-3.5 h-3.5" />
        {{ card.cost }}
      </span>
    </div>

    <div
      class="wb-on-image absolute inset-x-0 bottom-0 flex flex-col bg-gradient-to-t from-wb-canvas via-wb-canvas/85 to-transparent"
      :class="bottomPadClass"
    >
      <div
        class="text-wb-strong font-semibold truncate"
        :class="size === 'sm' ? 'wb-label' : size === 'lg' ? 'wb-heading' : 'wb-subheading'"
      >
        {{ card.name }}
      </div>

      <div v-if="visibleKeywords.length > 0" class="flex flex-wrap gap-1">
        <UiBadge v-for="kw in visibleKeywords" :key="kw" tone="info">
          {{ formatKeyword(kw) }}
        </UiBadge>
      </div>

      <p
        v-if="card.rules_text"
        class="text-wb-muted"
        :class="size === 'lg' ? 'wb-body line-clamp-3' : 'wb-hint line-clamp-2'"
      >
        <CardRulesText :card="card" />
      </p>

      <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-1 pt-1.5 border-t border-wb-line">
        <div class="flex flex-wrap items-center gap-1">
          <!-- Small tiles have no room for the badge; their border shows the rarity. -->
          <span v-if="size === 'sm'" class="sr-only">{{ rarityLabel }}</span>
          <UiBadge v-else :tone="RARITY_TONE[card.rarity] || 'neutral'">{{ rarityLabel }}</UiBadge>
          <PowerBadge :power="power" />
        </div>
        <div v-if="card.kind === 'FIGHTER'" class="flex items-center gap-2 wb-label text-wb-strong">
          <span class="inline-flex items-center gap-0.5" aria-label="Might">
            <Swords class="w-3.5 h-3.5 text-wb-warn" />
            {{ card.might }}
          </span>
          <span class="inline-flex items-center gap-0.5" aria-label="Endurance">
            <Shield class="w-3.5 h-3.5 text-wb-info" />
            {{ card.endurance }}
          </span>
        </div>
        <span v-else-if="card.kind === 'SEAL'" class="wb-hint text-wb-muted">
          {{ card.duration ? `${card.duration}t` : 'Permanent' }}
        </span>
      </div>
    </div>
  </div>
</template>
