<script setup lang="ts">
import { computed } from 'vue'
import { Flame, Shield, Sparkles, Swords, Wand2, Bookmark } from 'lucide-vue-next'
import type { CardDefinition } from '@/types/cards'
import UiBadge, { type BadgeTone } from '@/components/ui/UiBadge.vue'

const props = withDefaults(
  defineProps<{
    card: CardDefinition
    size?: 'sm' | 'md' | 'lg'
    interactive?: boolean
  }>(),
  { size: 'md', interactive: true },
)

const RARITY_TONE: Record<string, BadgeTone> = {
  COMMON: 'neutral',
  UNCOMMON: 'info',
  RARE: 'ai',
  LEGENDARY: 'warn',
}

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

const paddingClass = computed(() => {
  if (props.size === 'sm') return 'p-2.5 gap-1.5'
  if (props.size === 'lg') return 'p-4 gap-3'
  return 'p-3 gap-2'
})

function formatKeyword(raw: string): string {
  const [name, value] = raw.split(':', 2)
  const title = name.charAt(0).toUpperCase() + name.slice(1).toLowerCase()
  return value ? `${title} ${value}` : title
}
</script>

<template>
  <div
    class="rounded-xl border border-wb-line bg-wb-surface flex flex-col transition-colors text-left"
    :class="[
      paddingClass,
      interactive ? 'cursor-pointer hover:border-wb-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent' : '',
    ]"
  >
    <div class="flex items-start justify-between gap-2">
      <div class="min-w-0">
        <div class="flex items-center gap-1.5 text-wb-muted wb-hint">
          <component :is="kindIcon" class="w-3.5 h-3.5 shrink-0" />
          <span>{{ kindLabel }}</span>
        </div>
        <div
          class="text-wb-text font-semibold truncate"
          :class="size === 'sm' ? 'wb-label' : size === 'lg' ? 'wb-heading' : 'wb-subheading'"
        >
          {{ card.name }}
        </div>
      </div>
      <span
        class="inline-flex items-center gap-0.5 rounded-md bg-wb-accent-soft text-wb-accent px-2 py-0.5 wb-label shrink-0"
        aria-label="Ember cost"
      >
        <Flame class="w-3.5 h-3.5" />
        {{ card.cost }}
      </span>
    </div>

    <div
      v-if="size !== 'sm'"
      class="aspect-[3/2] rounded-md border border-wb-line bg-wb-canvas flex items-center justify-center overflow-hidden"
    >
      <img
        v-if="card.image_url"
        :src="card.image_url"
        :alt="card.name"
        class="w-full h-full object-cover"
      />
      <Sparkles v-else class="w-6 h-6 text-wb-muted" />
    </div>

    <div v-if="card.keywords.length > 0" class="flex flex-wrap gap-1">
      <UiBadge v-for="kw in card.keywords" :key="kw" tone="info">
        {{ formatKeyword(kw) }}
      </UiBadge>
    </div>

    <p
      v-if="card.rules_text"
      class="text-wb-muted flex-1"
      :class="size === 'sm' ? 'wb-hint line-clamp-2' : 'wb-body line-clamp-3'"
    >
      {{ card.rules_text }}
    </p>

    <div class="flex items-center justify-between gap-2 pt-1 border-t border-wb-line">
      <UiBadge :tone="RARITY_TONE[card.rarity] || 'neutral'">
        {{ card.rarity.charAt(0) + card.rarity.slice(1).toLowerCase() }}
      </UiBadge>
      <div v-if="card.kind === 'FIGHTER'" class="flex items-center gap-2 wb-label text-wb-text">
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
</template>
