<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { Bookmark, Flame, Shield, Sparkles, Swords, Wand2, X } from 'lucide-vue-next'
import type { CardDefinition, FighterInstance } from '@/types/cards'
import { describeKeywords } from '@/utils/cardGlossary'
import { priceNeed } from '@/utils/diceNeed'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'
import CardAbilityBadge from '@/components/cards/CardAbilityBadge.vue'
import CardAbilityTag from '@/components/cards/CardAbilityTag.vue'
import CardDice from '@/components/cards/CardDice.vue'
import CardRulesText from '@/components/cards/CardRulesText.vue'

const props = withDefaults(
  defineProps<{
    card: CardDefinition | null
    fighter?: FighterInstance | null
  }>(),
  {
    fighter: null,
  },
)

const emit = defineEmits<{
  (e: 'close'): void
}>()

const RARITY_BORDER: Record<CardDefinition['rarity'], string> = {
  COMMON: 'border border-slate-500/70',
  UNCOMMON: 'border-2 border-sky-400/80 ring-1 ring-inset ring-sky-300/25',
  RARE: 'border-2 border-violet-400/85 ring-1 ring-inset ring-violet-300/35',
  LEGENDARY: 'border-2 border-amber-400 ring-2 ring-inset ring-amber-300/45 shadow-lg shadow-amber-500/20',
}

const RARITY_BADGE: Record<CardDefinition['rarity'], string> = {
  COMMON: 'border-slate-500/40 bg-slate-800/80 text-slate-200',
  UNCOMMON: 'border-sky-400/40 bg-sky-500/15 text-sky-200',
  RARE: 'border-violet-400/40 bg-violet-500/15 text-violet-200',
  LEGENDARY: 'border-amber-400/50 bg-amber-500/15 text-amber-200',
}

const innerFrameClass = computed(() => {
  if (props.card?.rarity === 'LEGENDARY') return 'border-amber-300/45'
  if (props.card?.rarity === 'RARE') return 'border-violet-300/30'
  return ''
})

const artUrl = computed(() => {
  const raw = props.card?.image_url
  return raw && hasRenderableImagePath(raw) ? getImageUrl(raw) : null
})

const kindMeta = computed(() => {
  if (props.card?.kind === 'TRICK') return { label: 'Trick', icon: Wand2 }
  if (props.card?.kind === 'SEAL') return { label: 'Seal', icon: Bookmark }
  return { label: 'Fighter', icon: Swords }
})

const rarityLabel = computed(() => {
  if (!props.card) return ''
  return props.card.rarity.charAt(0) + props.card.rarity.slice(1).toLowerCase()
})

const liveMight = computed(() => {
  if (!props.card) return 0
  if (!props.fighter) return props.card.might
  return props.fighter.might + props.fighter.might_bonus
})

const liveEndurance = computed(() => {
  if (!props.card) return 0
  if (!props.fighter) return props.card.endurance
  return props.fighter.endurance
})

const liveMaxEndurance = computed(() => {
  if (!props.card) return 0
  return props.fighter ? props.fighter.max_endurance : props.card.endurance
})

const keywordInfos = computed(() => {
  if (!props.card) return []
  return describeKeywords([...props.card.keywords, ...(props.fighter?.keywords ?? [])])
})

const attributionLine = computed(() => {
  if (!props.card) return ''
  const parts: string[] = []
  parts.push(`v${props.card.version || '1.0'}`)
  if (props.card.author) parts.push(`Author: ${props.card.author}`)
  if (props.card.copyright) parts.push(props.card.copyright)
  if (props.card.license) parts.push(props.card.license)
  return parts.join(' · ')
})

function handleKeydown(event: KeyboardEvent): void {
  if (props.card && event.key === 'Escape') {
    emit('close')
  }
}

onMounted(() => {
  document.addEventListener('keydown', handleKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('keydown', handleKeydown)
})
</script>

<template>
  <Teleport to="body">
    <div
      v-if="card"
      class="fixed inset-0 z-[240] flex items-center justify-center bg-slate-950/75 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      :aria-label="`${card.name} card details`"
      @click.self="emit('close')"
    >
      <div
        class="relative w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-2xl border border-slate-700/80 bg-slate-950 p-5 sm:p-6 shadow-2xl text-slate-100"
      >
        <button
          type="button"
          class="absolute right-3.5 top-3.5 inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-700/80 bg-slate-900 text-slate-300 hover:text-white hover:border-slate-500 transition-colors"
          aria-label="Close card details"
          @click="emit('close')"
        >
          <X class="w-4 h-4" />
        </button>

        <div class="grid grid-cols-1 sm:grid-cols-[220px_1fr] gap-5 pr-2">
          <!-- Left artwork card -->
          <div class="space-y-3">
            <div
              class="relative aspect-[2/3] w-full max-w-[240px] mx-auto overflow-hidden rounded-xl bg-slate-900"
              :class="RARITY_BORDER[card.rarity]"
            >
              <img
                v-if="artUrl"
                :src="artUrl"
                :alt="card.name"
                class="absolute inset-0 h-full w-full object-cover object-top"
              />
              <span v-else class="absolute inset-0 flex items-center justify-center text-slate-700">
                <Sparkles class="w-12 h-12" />
              </span>
              <span
                v-if="innerFrameClass"
                class="pointer-events-none absolute inset-1 rounded-lg border"
                :class="innerFrameClass"
                aria-hidden="true"
              />
              <div class="absolute inset-x-0 top-0 flex items-center justify-between gap-2 bg-gradient-to-b from-slate-950/85 via-slate-950/35 to-transparent px-3 pt-2.5 pb-6">
                <span class="inline-flex items-center gap-1 text-[11px] font-semibold uppercase text-slate-200">
                  <component :is="kindMeta.icon" class="w-3.5 h-3.5" />
                  {{ kindMeta.label }}
                </span>
                <span class="inline-flex items-center gap-0.5 rounded bg-slate-950/85 border border-amber-300/40 px-2 py-0.5 text-xs font-bold text-amber-300">
                  <Flame class="w-3.5 h-3.5" />{{ card.cost }}
                </span>
              </div>
              <div class="absolute inset-x-0 bottom-0 bg-gradient-to-t from-slate-950 via-slate-950/85 to-transparent px-3 pb-3 pt-16">
                <div class="text-base font-bold text-white leading-tight">{{ card.name }}</div>
              </div>
            </div>

            <p v-if="card.flavor" class="text-xs italic text-slate-400 leading-relaxed text-center">
              &ldquo;{{ card.flavor }}&rdquo;
            </p>
          </div>

          <!-- Right details & hover glossary -->
          <div class="space-y-4 min-w-0">
            <div>
              <h3 class="text-xl font-bold text-white pr-8 leading-tight">{{ card.name }}</h3>
              <div class="mt-2 flex flex-wrap items-center gap-2 text-xs">
                <span class="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 font-medium text-slate-200">
                  <component :is="kindMeta.icon" class="w-3.5 h-3.5 text-slate-400" />
                  {{ kindMeta.label }}
                </span>
                <span
                  class="inline-flex items-center rounded-md border px-2 py-0.5 font-medium"
                  :class="RARITY_BADGE[card.rarity]"
                >
                  {{ rarityLabel }}
                </span>
                <span class="inline-flex items-center gap-1 rounded-md border border-amber-400/35 bg-amber-500/10 px-2 py-0.5 font-semibold text-amber-200">
                  <Flame class="w-3.5 h-3.5" />
                  {{ card.cost }} Ember<CardDice v-if="card.dice_price" :need="priceNeed(card.dice_price)" />
                </span>
              </div>
            </div>

            <div
              v-if="card.kind === 'FIGHTER'"
              class="flex flex-wrap items-center gap-4 rounded-xl border border-slate-800 bg-slate-900/70 px-3.5 py-2.5 text-sm"
            >
              <div class="inline-flex items-center gap-1.5 font-semibold text-amber-200">
                <Swords class="w-4 h-4 text-amber-400" />
                <span>Might {{ liveMight }}</span>
                <span
                  v-if="fighter && fighter.might_bonus !== 0"
                  class="text-xs font-normal text-slate-400"
                >
                  (base {{ card.might }})
                </span>
              </div>
              <div class="inline-flex items-center gap-1.5 font-semibold text-sky-200">
                <Shield class="w-4 h-4 text-sky-400" />
                <span>
                  Endurance {{ liveEndurance }}<template v-if="fighter">/{{ liveMaxEndurance }}</template>
                </span>
              </div>
            </div>

            <div
              v-else-if="card.kind === 'SEAL'"
              class="rounded-xl border border-slate-800 bg-slate-900/70 px-3.5 py-2 text-xs text-slate-300"
            >
              Duration:
              <span class="font-semibold text-white">
                {{ card.duration ? `${card.duration} turn${card.duration === 1 ? '' : 's'}` : 'Permanent' }}
              </span>
            </div>

            <div v-if="card.rules_text" class="space-y-1">
              <div class="text-[11px] font-bold uppercase text-slate-400">Rules text</div>
              <p class="text-sm text-slate-200 leading-relaxed"><CardRulesText :card="card" /></p>
            </div>

            <div v-if="keywordInfos.length > 0 || card.abilities.length > 0" class="space-y-2">
              <div>
                <div class="text-[11px] font-bold uppercase text-slate-400">Keywords &amp; abilities</div>
                <p class="text-xs text-slate-400">
                  Hover an ability or keyword for a short rules explanation.
                </p>
              </div>
              <div class="flex flex-wrap gap-2">
                <CardAbilityBadge
                  v-for="kw in keywordInfos"
                  :key="`kw-${kw.key}-${kw.label}`"
                  :label="kw.label"
                  :title="kw.label"
                  :description="kw.description"
                  tone="info"
                />
                <CardAbilityTag v-for="(ab, idx) in card.abilities" :key="`ab-${idx}`" :ability="ab" />
              </div>
            </div>

            <div
              v-if="attributionLine"
              class="pt-3 border-t border-slate-800 text-[11px] text-slate-400"
            >
              <span>v{{ card.version || '1.0' }}</span>
              <template v-if="card.author"> · Author: {{ card.author }}</template>
              <template v-if="card.copyright"> · {{ card.copyright }}</template>
              <template v-if="card.license">
                ·
                <a
                  v-if="card.license_url"
                  :href="card.license_url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="underline hover:text-slate-200"
                >{{ card.license }}</a>
                <template v-else>{{ card.license }}</template>
              </template>
            </div>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>
