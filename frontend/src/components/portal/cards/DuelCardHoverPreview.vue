<script setup lang="ts">
import { computed } from 'vue'
import type { CSSProperties } from 'vue'
import type { CardDefinition } from '@/types/cards'
import { describeKeywords, describeScaledNow } from '@/utils/cardGlossary'
import CardDice from '@/components/cards/CardDice.vue'
import CardRulesText from '@/components/cards/CardRulesText.vue'
import { priceNeed } from '@/utils/diceNeed'
import type { PileSizes } from '@/utils/discardScaling'
import { innerRarityFrame, RARITY_HAND_BORDER } from '@/utils/duelCardFrame'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'
import type { TalewyrdFighterData } from './arena/types'

/** Floating card preview: a fighter in the arena, or a hand card or seal when `fighter` is null. */
const props = defineProps<{
  card: CardDefinition
  fighter: TalewyrdFighterData | null
  position: CSSProperties
  /** Both discard piles as the card's owner sees them, for abilities that count them. */
  piles: PileSizes
  /** How long a seal in play still lasts. */
  sealNote?: string
}>()

const artUrl = computed(() => {
  const raw = props.card.image_url
  return raw && hasRenderableImagePath(raw) ? getImageUrl(raw) : null
})

const keywords = computed(() => describeKeywords([...props.card.keywords, ...(props.fighter?.keywords ?? [])]))

// The rules text repeats the keywords, which a fighter's preview already explains one by one.
const showsKeywordsApart = computed(() => props.fighter !== null && keywords.value.length > 0)

const scaledNow = computed(() => {
  // A fighter in play has its entry effect behind it.
  const open = props.card.abilities.filter((ability) => !props.fighter || ability.trigger !== 'ON_PLAY')
  return describeScaledNow(open, props.piles).join('; ')
})

const statsLine = computed(() => {
  const { card, fighter } = props
  if (fighter) {
    const dieBonus = fighter.attackDieBonus ?? 0
    const dieNote = dieBonus > 0 ? ` (die +${dieBonus})` : ''
    return `Might ${fighter.might + fighter.mightBonus + dieBonus}${dieNote} · Endurance ${fighter.endurance}/${fighter.maxEndurance}`
  }
  if (card.kind === 'FIGHTER') return ` · Might ${card.might} · Endurance ${card.endurance}`
  if (card.kind === 'SEAL' && props.sealNote) return ` · ${props.sealNote}`
  if (card.kind === 'SEAL') {
    return ` · ${card.duration ? `Lasts ${card.duration} turns` : 'Permanent'}`
  }
  return ''
})
</script>

<template>
  <Teleport to="body">
    <div
      class="fixed z-[260] pointer-events-none w-[232px] aspect-[2/3] overflow-hidden rounded-xl bg-slate-950 shadow-2xl text-xs text-slate-200"
      :class="RARITY_HAND_BORDER[card.rarity]"
      :style="position"
    >
      <img
        v-if="artUrl"
        :src="artUrl"
        :alt="card.name"
        class="absolute inset-0 w-full h-full object-cover object-top"
      />
      <span
        v-if="innerRarityFrame(card.rarity)"
        class="pointer-events-none absolute inset-1 rounded-lg border"
        :class="innerRarityFrame(card.rarity)"
        aria-hidden="true"
      />
      <div class="absolute inset-x-0 bottom-0 bg-gradient-to-t from-slate-950 via-slate-950/92 to-transparent px-3 pb-3 pt-20 space-y-1.5">
        <div class="font-bold text-white text-sm leading-tight">{{ fighter?.name ?? card.name }}</div>
        <div class="text-amber-300 font-semibold">
          <template v-if="!fighter">{{ card.cost }} Ember<template v-if="card.dice_price">{{ ' ' }}<CardDice :need="priceNeed(card.dice_price)" /></template></template>{{ statsLine }}
        </div>
        <div v-if="keywords.length > 0" class="space-y-1">
          <div
            v-for="kw in keywords"
            :key="`tip-kw-${kw.key}`"
            class="rounded border border-sky-400/35 bg-sky-500/15 px-1.5 py-0.5 text-[10px] leading-snug text-sky-100"
          >
            <span class="font-semibold text-sky-200">{{ kw.label }}:</span>
            {{ kw.description }}
          </div>
        </div>
        <p
          v-if="card.rules_text"
          class="text-[11px] text-slate-300 leading-snug"
          :class="{ 'line-clamp-3': fighter }"
        >
          <CardRulesText v-if="showsKeywordsApart" :abilities="card.abilities" />
          <CardRulesText v-else :card="card" />
        </p>
        <p v-if="scaledNow" class="text-[11px] font-semibold text-amber-200">Now: {{ scaledNow }}.</p>
        <p class="text-[10px] text-slate-400 pt-1 border-t border-white/10">
          {{ sealNote ? 'Click for details' : fighter ? 'Click enemy or right-click any card for details' : 'Right-click for details' }}
        </p>
      </div>
    </div>
  </Teleport>
</template>
