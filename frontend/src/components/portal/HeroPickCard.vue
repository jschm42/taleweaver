<script setup lang="ts">
/**
 * One hero on the session start screen, styled like the character sheet's Hero tab: the
 * portrait fills the card, name, role, tags, teaser and backstory are laid over it.
 * Styles: skins/heroSelect.css.
 */
import { computed, ref } from 'vue'
import { Check } from 'lucide-vue-next'
import type { HeroCard } from '@/types/heroes'
import { getImageUrl } from '@/utils/game_icons'
import { vDropCap } from '@/skins/vDropCap'

export type HeroPickSize = 'xl' | 'lg' | 'md' | 'sm' | 'xs'

const props = defineProps<{
  hero: HeroCard
  size: HeroPickSize
  selected: boolean
  knownTags: Set<string>
}>()

const emit = defineEmits<{
  select: []
  confirm: []
}>()

const broken = ref(false)
const portraitUrl = computed(() => {
  if (broken.value || !props.hero.profile_image) return null
  return getImageUrl(props.hero.profile_image) || props.hero.profile_image
})
const showDropCap = computed(() => props.size === 'xl')
const isLibrary = computed(() => props.hero.source === 'library')
const isAdjusted = computed(() => Object.keys(props.hero.adjusted ?? {}).length > 0)
const unavailableTalents = computed(() => props.hero.unavailable_talents ?? [])
</script>

<template>
  <button
    type="button"
    role="radio"
    :aria-checked="props.selected"
    :aria-label="`${props.hero.name}${props.hero.role ? `, ${props.hero.role}` : ''}`"
    :tabindex="props.selected ? 0 : -1"
    class="tw-hero-pick"
    :class="{ 'is-selected': props.selected }"
    :data-size="props.size"
    @click="emit('select')"
    @dblclick="emit('confirm')"
  >
    <img v-if="portraitUrl" :src="portraitUrl" alt="" aria-hidden="true" class="tw-hero-pick-ambient" />
    <figure class="tw-hero-pick-portrait">
      <img
        v-if="portraitUrl"
        :src="portraitUrl"
        alt=""
        class="w-full h-full object-cover object-top"
        @error="broken = true"
      />
      <div v-else class="w-full h-full flex items-center justify-center">
        <img src="@/assets/svg/upper-body-bust-silhouette.svg" alt="" class="tw-dialog-silhouette w-2/3 h-2/3 object-contain" />
      </div>
    </figure>

    <span v-if="props.selected" class="tw-hero-pick-check" aria-hidden="true">
      <Check class="w-4 h-4" />
    </span>

    <div class="tw-hero-pick-copy">
      <div class="tw-hero-pick-identity">
        <h4 class="tw-dialog-title tw-hero-pick-name">{{ props.hero.name }}</h4>
        <div v-if="props.hero.role || isLibrary" class="tw-dialog-eyebrow text-xs sm:text-sm mt-1">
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
      </div>

      <p v-if="props.hero.teaser && props.size !== 'xs'" class="tw-hero-pick-teaser tw-muted text-sm">
        {{ props.hero.teaser }}
      </p>

      <p v-if="isAdjusted" class="tw-hero-pick-note tw-muted text-xs">
        Stats adjusted to this adventure's limits.
      </p>
      <p v-if="unavailableTalents.length" class="tw-hero-pick-note tw-muted text-xs">
        Not available here: {{ unavailableTalents.join(', ') }}
      </p>

      <section v-if="props.hero.description" class="tw-narration">
        <div class="tw-narration-label">Backstory</div>
        <p v-if="showDropCap" v-drop-cap class="tw-narration-text">{{ props.hero.description }}</p>
        <p v-else class="tw-narration-text tw-narration-text--no-dropcap">{{ props.hero.description }}</p>
      </section>
    </div>
  </button>
</template>
