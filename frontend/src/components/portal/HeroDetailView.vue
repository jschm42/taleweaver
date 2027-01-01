<script setup lang="ts">
/**
 * Everything about one hero on the session start screen: portrait, identity, stats, backstory,
 * goal, personality, starting items, talents and special actions. Opened from a hero tile's
 * Details button (HeroSelectModal) and used as the preview of a new own character
 * (HeroCreateStep). Narrow containers stack the portrait above the text (container query in
 * skins/heroSelect.css).
 */
import { computed, ref, watch } from 'vue'
import { Package, Sparkles, Swords } from 'lucide-vue-next'
import type { HeroAbility, HeroCard } from '@/types/heroes'
import { getImageUrl } from '@/utils/game_icons'
import { HERO_STATS, originalValue, statValue } from './heroStats'

const props = defineProps<{
  hero: HeroCard
  knownTags: Set<string>
}>()

const broken = ref(false)
watch(
  () => props.hero.profile_image,
  () => {
    broken.value = false
  },
)
const portraitUrl = computed(() => {
  if (broken.value || !props.hero.profile_image) return null
  return getImageUrl(props.hero.profile_image) || props.hero.profile_image
})
const isLibrary = computed(() => props.hero.source === 'library')
const isAdjusted = computed(() => Object.keys(props.hero.adjusted ?? {}).length > 0)
const texts = computed(() =>
  [
    { label: 'Backstory', text: props.hero.description },
    { label: 'Goal', text: props.hero.goal },
    { label: 'Personality', text: props.hero.personality },
  ].filter((entry) => entry.text),
)
const items = computed(() => props.hero.items ?? [])
const abilities = computed(() =>
  [
    { label: 'Talents', icon: Sparkles, list: props.hero.talents ?? [] },
    { label: 'Special actions', icon: Swords, list: props.hero.special_actions ?? [] },
  ].filter((group) => group.list.length),
)

function itemImage(url: string | null): string | null {
  return url ? getImageUrl(url) || url : null
}

function costLabel(ability: HeroAbility): string {
  const parts = []
  if (ability.cost) parts.push(`${ability.cost} ${ability.cost_type === 'stamina' ? 'STA' : 'MP'}`)
  if (ability.max_uses) parts.push(`${ability.max_uses}x`)
  return parts.join(' · ')
}
</script>

<template>
  <article class="tw-hero-detail" :aria-label="`${props.hero.name}: details`">
    <figure class="tw-hero-detail-portrait" :class="{ 'is-empty': !portraitUrl }">
      <img v-if="portraitUrl" :src="portraitUrl" alt="" class="w-full h-full object-cover object-top" @error="broken = true" />
      <div v-else class="w-full h-full flex items-center justify-center">
        <img src="@/assets/svg/upper-body-bust-silhouette.svg" alt="" class="tw-dialog-silhouette w-2/3 h-2/3 object-contain" />
      </div>
    </figure>

    <div class="tw-hero-detail-body">
      <header>
        <h4 class="tw-dialog-title tw-hero-detail-name">{{ props.hero.name }}</h4>
        <div v-if="props.hero.role || isLibrary" class="tw-dialog-eyebrow text-sm mt-1">
          {{ props.hero.role }}<span v-if="isLibrary" class="tw-hero-pick-own">Your character</span>
        </div>
        <div v-if="props.hero.tags.length" class="flex flex-wrap gap-1.5 mt-2">
          <span
            v-for="tag in props.hero.tags"
            :key="tag"
            class="tw-dialog-chip"
            :class="{ 'opacity-60': !props.knownTags.has(tag) }"
          >{{ tag }}</span>
        </div>
        <p v-if="props.hero.teaser" class="tw-hero-pick-teaser tw-muted text-sm mt-3">{{ props.hero.teaser }}</p>
      </header>

      <dl class="flex flex-wrap gap-2" :aria-label="`${props.hero.name}: vitals and attributes`">
        <div v-for="stat in HERO_STATS" :key="stat.key" class="tw-hero-pick-stat">
          <dt class="tw-muted text-[11px] font-bold">{{ stat.label }}</dt>
          <dd class="tw-dialog-title text-base">
            {{ statValue(props.hero, stat.key) }}
            <s v-if="originalValue(props.hero, stat.key) !== null" class="tw-muted text-xs" :aria-label="`was ${originalValue(props.hero, stat.key)}`">{{ originalValue(props.hero, stat.key) }}</s>
          </dd>
        </div>
      </dl>
      <p v-if="isAdjusted" class="tw-muted text-xs">Stats adjusted to this adventure's limits.</p>
      <p v-if="props.hero.unavailable_talents?.length" class="tw-muted text-xs">
        Not available here: {{ props.hero.unavailable_talents.join(', ') }}
      </p>

      <section v-for="entry in texts" :key="entry.label" class="tw-narration">
        <div class="tw-narration-label">{{ entry.label }}</div>
        <p class="tw-narration-text tw-narration-text--no-dropcap">{{ entry.text }}</p>
      </section>

      <section v-if="items.length" class="tw-hero-detail-section">
        <h5 class="tw-dialog-eyebrow text-xs">Starting items</h5>
        <ul class="tw-hero-detail-items">
          <li v-for="item in items" :key="item.id" class="tw-hero-detail-item" :title="item.description || undefined">
            <span class="tw-hero-detail-item-icon">
              <img v-if="itemImage(item.image_url)" :src="itemImage(item.image_url) ?? undefined" alt="" class="w-full h-full object-cover" />
              <Package v-else class="w-5 h-5" aria-hidden="true" />
            </span>
            <span class="min-w-0">
              <span class="tw-dialog-title text-sm block truncate">{{ item.name }}</span>
              <span class="tw-muted text-xs block truncate">{{ item.slot ? `Worn: ${item.slot}` : 'Carried' }}</span>
            </span>
          </li>
        </ul>
      </section>

      <section v-for="group in abilities" :key="group.label" class="tw-hero-detail-section">
        <h5 class="tw-dialog-eyebrow text-xs">{{ group.label }}</h5>
        <ul class="space-y-2">
          <li v-for="ability in group.list" :key="ability.name" class="tw-hero-detail-ability">
            <component :is="group.icon" class="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span class="min-w-0">
              <span class="tw-dialog-title text-sm">{{ ability.name }}</span>
              <span v-if="costLabel(ability)" class="tw-muted text-xs ml-2">{{ costLabel(ability) }}</span>
              <span v-if="ability.description" class="tw-muted text-sm block">{{ ability.description }}</span>
            </span>
          </li>
        </ul>
      </section>
    </div>
  </article>
</template>
