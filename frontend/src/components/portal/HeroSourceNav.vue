<script setup lang="ts">
/**
 * The ways to a hero, as a column of large buttons left of the hero selection: the adventure's
 * prepared heroes, the player's own characters or a new character written by the AI. The modal
 * passes the ways on offer (`kinds`) and shows the column only when there is more than one.
 * Styles: skins/heroSelect.css.
 */
import { computed } from 'vue'
import { BookUser, Sparkles, UserRound } from 'lucide-vue-next'
import type { HeroCard } from '@/types/heroes'

export type HeroSourceKind = 'adventure' | 'library' | 'create'

const props = defineProps<{
  kinds: HeroSourceKind[]
  active: HeroSourceKind
  prepared: HeroCard[]
  own: HeroCard[]
}>()

const emit = defineEmits<{ pick: [kind: HeroSourceKind] }>()

const tiles = computed(() =>
  [
    {
      kind: 'adventure' as const,
      title: 'Prepared heroes',
      text: props.prepared.length === 1 ? 'Written for this adventure' : `${props.prepared.length} written for this adventure`,
      icon: BookUser,
    },
    {
      kind: 'library' as const,
      title: 'My characters',
      text: props.own.length === 1 ? 'Your own character' : `${props.own.length} own characters`,
      icon: UserRound,
    },
    {
      kind: 'create' as const,
      title: 'Create a new hero',
      text: 'Describe a hero, the AI writes it',
      icon: Sparkles,
    },
  ].filter((tile) => props.kinds.includes(tile.kind)),
)
</script>

<template>
  <nav class="tw-hero-source-nav" aria-label="Where your hero comes from">
    <button
      v-for="tile in tiles"
      :key="tile.kind"
      type="button"
      class="tw-hero-source"
      :class="{ 'is-active': tile.kind === props.active }"
      :aria-current="tile.kind === props.active ? 'page' : undefined"
      @click="emit('pick', tile.kind)"
    >
      <component :is="tile.icon" class="tw-hero-source-icon" aria-hidden="true" />
      <span class="tw-hero-source-copy">
        <span class="tw-dialog-title tw-hero-source-title">{{ tile.title }}</span>
        <span class="tw-muted text-sm">{{ tile.text }}</span>
      </span>
    </button>
  </nav>
</template>
