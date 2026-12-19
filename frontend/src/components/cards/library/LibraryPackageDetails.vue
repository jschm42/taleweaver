<script setup lang="ts">
import { computed } from 'vue'
import type { LibraryPackage, LibraryPackageDetails } from '@/types/cardLibrary'
import { formatBytes } from '@/utils/editor_utils'
import { formatAgeRating, formatContentWarnings } from '@/utils/contentRating'
import { packageSummary } from '@/utils/cardLibrary'
import CardTile from '@/components/cards/CardTile.vue'
import DeckCoverThumb from '@/components/cards/DeckCoverThumb.vue'
import DeckCurveCharts from '@/components/cards/DeckCurveCharts.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'

/** Everything in one package; `details` is null while it loads or after it failed. */
const props = defineProps<{
  item: LibraryPackage
  details: LibraryPackageDetails | null
  failed: boolean
}>()

const cover = computed(() => ({ source: 'image' as const, card_id: null, image_url: props.item.cover_url }))
const info = computed(() => props.details?.package ?? null)
const warnings = computed(() => formatContentWarnings(props.item.content_warnings))
</script>

<template>
  <div class="space-y-5">
    <div class="flex gap-4">
      <DeckCoverThumb :cover="cover" />
      <div class="min-w-0 space-y-1">
        <h3 class="wb-heading break-words">{{ item.title }}</h3>
        <p class="wb-hint">
          <template v-if="item.author">by {{ item.author }} &middot; </template>version {{ item.version }}
          &middot; {{ packageSummary(item) }} &middot; {{ formatBytes(item.size_bytes) }} &middot;
          {{ formatAgeRating(item.age_rating) }}
        </p>
        <p v-if="info?.description || item.teaser" class="wb-body break-words">
          {{ info?.description || item.teaser }}
        </p>
        <p v-if="info?.copyright" class="wb-hint break-words">{{ info.copyright }}</p>
        <p class="wb-hint">
          License:
          <a
            v-if="info?.license && info.license_url"
            :href="info.license_url"
            target="_blank"
            rel="noopener noreferrer"
            class="underline hover:text-wb-strong"
          >{{ info.license }}</a>
          <template v-else>{{ item.license || 'not stated' }}</template>
        </p>
        <p v-if="warnings" class="wb-hint text-wb-warn">Content: {{ warnings }}</p>
      </div>
    </div>

    <template v-if="details">
      <UiNotice v-if="details.deck && !details.deck.validation.valid" tone="warn">
        The deck cannot be played yet: {{ details.deck.validation.errors.join(' ') }}
      </UiNotice>

      <template v-if="details.deck">
        <DeckCurveCharts :validation="details.deck.validation" />
        <div class="flex flex-wrap items-center gap-2">
          <span class="wb-label">Dice</span>
          <UiBadge v-for="(die, index) in details.deck.dice_bag" :key="index" tone="neutral">
            {{ die.name }}: {{ die.faces.map((face) => (face === 'STAR' ? '★' : face)).join(' ') }}
          </UiBadge>
        </div>
      </template>

      <ul class="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
        <li v-for="card in details.cards" :key="`${card.base}-${card.definition.id}`" class="space-y-1.5">
          <CardTile :card="card.definition" size="sm" :interactive="false" />
          <p class="wb-hint">
            <template v-if="details.deck">{{ card.count }}&times;</template>
            <template v-if="card.base"> from the base set</template>
          </p>
        </li>
      </ul>
    </template>
    <div v-else-if="!failed" class="flex items-center justify-center gap-3 py-12" role="status">
      <UiSpinner />
      <span class="wb-body">Loading the cards...</span>
    </div>
  </div>
</template>
