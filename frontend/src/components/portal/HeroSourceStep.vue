<script setup lang="ts">
/**
 * First step of the hero selection when an adventure offers both kinds of heroes: the player
 * picks the adventure's prepared heroes or their own characters (where they may also create a
 * new one). Styles: skins/heroSelect.css.
 */
import { computed } from 'vue'
import { BookUser, Sparkles } from 'lucide-vue-next'
import type { HeroCard } from '@/types/heroes'
import { getImageUrl } from '@/utils/game_icons'

export type HeroSourceKind = 'adventure' | 'library'

const props = defineProps<{
  prepared: HeroCard[]
  own: HeroCard[]
}>()

const emit = defineEmits<{ pick: [kind: HeroSourceKind] }>()

/** Up to three portraits as a fanned preview of the heroes behind a tile. */
function portraits(heroes: HeroCard[]): string[] {
  return heroes
    .map((hero) => (hero.profile_image ? getImageUrl(hero.profile_image) || hero.profile_image : ''))
    .filter(Boolean)
    .slice(0, 3)
}

const tiles = computed(() => [
  {
    kind: 'adventure' as const,
    title: 'Prepared heroes',
    text: props.prepared.length === 1 ? 'The hero written for this adventure.' : `${props.prepared.length} heroes written for this adventure.`,
    images: portraits(props.prepared),
    icon: BookUser,
  },
  {
    kind: 'library' as const,
    title: props.own.length ? 'My characters' : 'Create your own hero',
    text: props.own.length
      ? `Play ${props.own.length === 1 ? 'your own character' : `one of your ${props.own.length} own characters`}, or create a new one.`
      : 'Describe a hero and let the AI write the character for this adventure.',
    images: portraits(props.own),
    icon: Sparkles,
  },
])
</script>

<template>
  <div class="tw-hero-source-grid">
    <button
      v-for="tile in tiles"
      :key="tile.kind"
      type="button"
      class="tw-hero-source"
      @click="emit('pick', tile.kind)"
    >
      <span class="tw-hero-source-portraits" aria-hidden="true">
        <img
          v-for="(image, index) in tile.images"
          :key="image"
          :src="image"
          alt=""
          :style="{ '--o': index - (tile.images.length - 1) / 2 }"
        />
        <component :is="tile.icon" v-if="!tile.images.length" class="tw-hero-source-icon" />
      </span>
      <span class="tw-hero-source-copy">
        <span class="tw-dialog-title tw-hero-source-title">{{ tile.title }}</span>
        <span class="tw-muted text-sm">{{ tile.text }}</span>
      </span>
    </button>
  </div>
</template>
