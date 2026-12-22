<script setup lang="ts">
import { computed } from 'vue'
import { Download, RefreshCw } from 'lucide-vue-next'
import type { LibraryPackage } from '@/types/cardLibrary'
import { formatAgeRating } from '@/utils/contentRating'
import { ownedText, packageSummary } from '@/utils/cardLibrary'
import DeckTile from '@/components/cards/DeckTile.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'

const props = defineProps<{ item: LibraryPackage; installing: boolean; disabled: boolean }>()

defineEmits<{ details: []; install: []; openDeck: [deckId: string] }>()

const owned = computed(() => ownedText(props.item))
</script>

<template>
  <DeckTile :title="item.title" :cover-url="item.cover_url">
    <template #badges>
      <UiBadge v-if="item.update_available" tone="info">Update</UiBadge>
      <UiBadge v-else-if="item.installed" tone="accent">Installed</UiBadge>
      <UiBadge v-if="item.age_rating !== null">{{ formatAgeRating(item.age_rating) }}</UiBadge>
    </template>
    <p class="wb-hint">{{ packageSummary(item) }}</p>
    <p class="wb-hint truncate">
      <template v-if="item.author">by {{ item.author }} &middot; </template>version {{ item.version }}
    </p>
    <p v-if="item.teaser" class="wb-hint line-clamp-2 break-words">{{ item.teaser }}</p>
    <p v-if="owned" class="wb-hint">{{ owned }}</p>
    <template #actions>
      <UiButton size="sm" :disabled="disabled" @click="$emit('details')">Details</UiButton>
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
    </template>
  </DeckTile>
</template>
