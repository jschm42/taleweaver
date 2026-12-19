<script setup lang="ts">
import { computed } from 'vue'
import { Download, RefreshCw } from 'lucide-vue-next'
import type { LibraryPackage } from '@/types/cardLibrary'
import { formatAgeRating } from '@/utils/contentRating'
import { ownedText, packageSummary } from '@/utils/cardLibrary'
import DeckCoverThumb from '@/components/cards/DeckCoverThumb.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'

const props = defineProps<{ item: LibraryPackage; installing: boolean; disabled: boolean }>()

defineEmits<{ details: []; install: []; openDeck: [deckId: string] }>()

const cover = computed(() => ({ source: 'image' as const, card_id: null, image_url: props.item.cover_url }))
const owned = computed(() => ownedText(props.item))
</script>

<template>
  <article class="flex gap-4 rounded-xl border border-wb-line bg-wb-canvas p-3">
    <DeckCoverThumb :cover="cover" />
    <div class="flex min-w-0 flex-1 flex-col gap-1">
      <div class="flex items-start justify-between gap-2">
        <h3 class="wb-subheading min-w-0 break-words">{{ item.title }}</h3>
        <UiBadge v-if="item.update_available" tone="info">Update</UiBadge>
        <UiBadge v-else-if="item.installed" tone="accent">Installed</UiBadge>
      </div>
      <p class="wb-hint">
        {{ packageSummary(item) }}
        <template v-if="item.age_rating !== null"> &middot; {{ formatAgeRating(item.age_rating) }}</template>
      </p>
      <p class="wb-hint break-words">
        <template v-if="item.author">by {{ item.author }} &middot; </template>version {{ item.version }}
      </p>
      <p v-if="item.teaser" class="wb-body line-clamp-2 break-words">{{ item.teaser }}</p>
      <p v-if="owned" class="wb-hint">{{ owned }}</p>
      <div class="mt-auto flex flex-wrap gap-2 pt-2">
        <UiButton size="sm" variant="ghost" :disabled="disabled" @click="$emit('details')">Details</UiButton>
        <UiButton
          v-if="item.update_available || !item.installed"
          size="sm"
          :icon="item.update_available ? RefreshCw : Download"
          :loading="installing"
          :disabled="disabled"
          @click="$emit('install')"
        >
          {{ item.update_available ? 'Update' : 'Install' }}
        </UiButton>
        <UiButton
          v-else-if="item.deck_id"
          size="sm"
          :disabled="disabled"
          @click="$emit('openDeck', item.deck_id)"
        >
          Open deck
        </UiButton>
      </div>
    </div>
  </article>
</template>
