<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Image as ImageIcon } from 'lucide-vue-next'
import type { CardCatalogItem, DeckCoverChoice, DeckEntry, UserDeckRecord } from '@/types/cards'
import { useCardArtDrafts } from '@/composables/useCardArtDrafts'
import { coverCards, coverUrl, validCoverChoice } from '@/utils/deckCover'
import { getImageUrl } from '@/utils/game_icons'
import ArtChoiceGrid from '@/components/cards/ArtChoiceGrid.vue'
import DeckCoverGenerator from '@/components/cards/DeckCoverGenerator.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'

/** Deck cover: automatic, the artwork of a card in the deck, or an own 2:3 image. */
const cover = defineModel<DeckCoverChoice>('cover', { required: true })

const props = defineProps<{
  saved: UserDeckRecord['cover']
  name: string
  description: string
  cards: DeckEntry[]
  catalog: CardCatalogItem[]
  imageStyle: string | null
}>()

const SAVED = 'saved'
const SOURCES: { value: DeckCoverChoice['source']; label: string }[] = [
  { value: 'auto', label: 'Automatic' },
  { value: 'card', label: 'Card from the deck' },
  { value: 'image', label: 'Own image' },
]

const art = useCardArtDrafts()
// What the panel offers; the cover itself only changes once an image is picked.
const mode = ref(cover.value.source)

const ownImageUrl = computed(() => (props.saved.source === 'image' ? props.saved.image_url : null))
const illustrated = computed(() => coverCards(props.cards, props.catalog))
const choice = computed(() => validCoverChoice(cover.value, props.cards))
const previewUrl = computed(() => coverUrl(choice.value, ownImageUrl.value, illustrated.value))

const cardChoices = computed(() =>
  illustrated.value.map((card) => ({ id: card.id, url: card.url, label: card.name })),
)
const imageChoices = computed(() => [
  ...(ownImageUrl.value ? [{ id: SAVED, url: ownImageUrl.value, label: 'Current' }] : []),
  ...art.drafts.value.map((url, index) => ({
    id: url,
    url,
    label: `Draft ${index + 1}`,
    removable: true,
  })),
])
const selectedImage = computed(() =>
  choice.value.source === 'image' ? (choice.value.draft_url ?? SAVED) : null,
)

function setMode(next: DeckCoverChoice['source']): void {
  mode.value = next
  if (next === 'auto') cover.value = { source: 'auto', card_id: null, draft_url: null }
}

function pickCard(id: string): void {
  cover.value = { source: 'card', card_id: id, draft_url: null }
}

function pickImage(id: string): void {
  cover.value = { source: 'image', card_id: null, draft_url: id === SAVED ? null : id }
}

function removeDraft(url: string): void {
  art.remove(url)
  if (cover.value.draft_url !== url) return
  if (ownImageUrl.value) pickImage(SAVED)
  else cover.value = { source: 'auto', card_id: null, draft_url: null }
}

// Saved or discarded from the save bar.
watch(() => cover.value.source, (source) => { mode.value = source })
// The saved image is a moved draft: the remaining drafts are done.
watch(ownImageUrl, (url) => art.reset(url), { immediate: true })
</script>

<template>
  <UiCard title="Deck cover">
    <div class="flex flex-col sm:flex-row gap-5">
      <div class="w-36 shrink-0">
        <img
          v-if="previewUrl"
          :src="getImageUrl(previewUrl)"
          alt="Deck cover"
          class="aspect-[2/3] w-full rounded-md border border-wb-line object-cover"
        />
        <div
          v-else
          class="flex aspect-[2/3] w-full flex-col items-center justify-center gap-2 rounded-md border border-dashed border-wb-line bg-wb-canvas p-3 text-center"
        >
          <ImageIcon class="h-6 w-6 text-wb-muted" aria-hidden="true" />
          <span class="wb-hint">No cover yet</span>
        </div>
      </div>

      <div class="min-w-0 flex-1 space-y-4">
        <UiSegmented :model-value="mode" :options="SOURCES" label="Cover source" @update:model-value="setMode($event as DeckCoverChoice['source'])" />
        <p v-if="ownImageUrl && choice.source !== 'image'" class="wb-hint text-wb-warn">
          Saving this choice deletes the deck's own image.
        </p>

        <p v-if="mode === 'auto'" class="wb-hint">Shows the first card of the deck that has artwork.</p>

        <template v-else-if="mode === 'card'">
          <p v-if="cardChoices.length === 0" class="wb-hint">
            No card in this deck has artwork yet. Generate card artwork below or use an own image.
          </p>
          <div v-else class="max-h-96 overflow-y-auto p-0.5 pr-1">
            <ArtChoiceGrid
              :choices="cardChoices"
              :selected="choice.source === 'card' ? choice.card_id : null"
              @select="pickCard"
            />
          </div>
        </template>

        <template v-else>
          <DeckCoverGenerator
            :art="art"
            :name="name"
            :description="description"
            :card-names="illustrated.map((card) => card.name)"
            :image-style="imageStyle"
            @added="pickImage"
          />
          <div v-if="imageChoices.length > 0" class="space-y-2 border-t border-wb-line pt-4">
            <p class="wb-hint">The chosen image is kept when you save the deck, the other drafts are deleted.</p>
            <ArtChoiceGrid
              :choices="imageChoices"
              :selected="selectedImage"
              @select="pickImage"
              @remove="removeDraft"
            />
          </div>
        </template>
      </div>
    </div>
  </UiCard>
</template>
