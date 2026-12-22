<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Copy, Layers, LayoutGrid, Library, Plus, ShieldAlert, Upload } from 'lucide-vue-next'
import type { CardCatalogItem, UserDeckRecord } from '@/types/cards'
import { api } from '@/composables/useApi'
import { cardsService } from '@/services/cardsService'
import { configState } from '@/store/config'
import { usePrompt } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { formatAgeRating } from '@/utils/contentRating'
import WorkbenchShell from '@/components/workbench/WorkbenchShell.vue'
import WorkbenchNav, { type WorkbenchNavGroup } from '@/components/workbench/WorkbenchNav.vue'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import DeckTile from '@/components/cards/DeckTile.vue'
import PowerBadge from '@/components/cards/PowerBadge.vue'
import DeckEditor from '@/components/cards/DeckEditor.vue'
import ExperimentalNotice from '@/components/cards/ExperimentalNotice.vue'
import CardLibraryModal from '@/components/cards/library/CardLibraryModal.vue'
import PackageExportModal from '@/components/cards/transfer/PackageExportModal.vue'
import PackageImportModal from '@/components/cards/transfer/PackageImportModal.vue'
import LibraryUpdateNotice from '@/components/cards/library/LibraryUpdateNotice.vue'
import { useCardUpdates } from '@/composables/useCardUpdates'
import type { LibraryTarget } from '@/types/cardLibrary'
import type { ImportResult } from '@/types/cardPackages'

const props = defineProps<{ deckId?: string }>()

const OVERVIEW = '__overview__'
const router = useRouter()
const prompt = usePrompt()
const toast = useToast()

const loading = ref(true)
const decks = ref<UserDeckRecord[]>([])
const starterDecks = ref<UserDeckRecord[]>([])
const cards = ref<CardCatalogItem[]>([])
const styleOptions = ref<string[]>([])
const importOpen = ref(false)
const libraryOpen = ref(false)
const exportOpen = ref(false)
const { deckUpdates, loadUpdates } = useCardUpdates()
const libraryTarget = ref<LibraryTarget | null>(null)

/** The library dialog, on one package when an update mark opened it. */
function openLibrary(target: LibraryTarget | null = null): void {
  libraryTarget.value = target
  libraryOpen.value = true
}

const currentDeck = computed(() => decks.value.find((d) => d.id === props.deckId) ?? null)

const currentUpdate = computed(() => deckUpdates.value.get(props.deckId ?? '') ?? null)

const currentCards = computed(() => {
  const ids = new Set(currentDeck.value?.cards.map((entry) => entry.card_id))
  return cards.value.filter((item) => ids.has(item.id))
})

const navGroups = computed<WorkbenchNavGroup[]>(() => {
  const overview = {
    title: 'Library',
    items: [
      { id: OVERVIEW, label: 'All decks', icon: LayoutGrid, badge: decks.value.length },
    ],
  }
  const userItems = decks.value.map((d) => ({
    id: d.id,
    label: d.name,
    icon: Layers,
    badge: d.validation.valid ? null : 'invalid',
    badgeTone: 'warn' as const,
  }))
  return userItems.length ? [overview, { title: 'My decks', items: userItems }] : [overview]
})

function open(id: string): void {
  if (id === OVERVIEW) router.push({ name: 'decks' })
  else router.push({ name: 'deck-edit', params: { deckId: id } })
}

async function loadStyles(): Promise<void> {
  try {
    const settings = await api.getSettings({ includeAvailableConstants: false })
    styleOptions.value = (settings.image_styles_catalog || [])
      .map((style) => String(style.name || style.id || ''))
      .filter(Boolean)
  } catch {
    styleOptions.value = []
  }
}

async function refreshCards(): Promise<void> {
  try {
    const cardRes = await cardsService.listCards()
    cards.value = cardRes.cards
  } catch {
    // Keep existing card catalog on transient refresh errors.
  }
}

async function loadAll(): Promise<void> {
  if (!configState.isTalewyrdEnabled) {
    loading.value = false
    return
  }
  loading.value = true
  void loadUpdates()
  try {
    const [deckRes, cardRes] = await Promise.all([
      cardsService.listDecks(),
      cardsService.listCards(),
      loadStyles(),
    ])
    decks.value = deckRes.decks
    starterDecks.value = deckRes.starter_decks
    cards.value = cardRes.cards
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to load decks.')
  } finally {
    loading.value = false
  }
}

async function createDeck(): Promise<void> {
  const name = await prompt({
    title: 'New deck',
    label: 'Deck name',
    placeholder: 'e.g. Harbor Ember',
    validate: (value) => (value.trim() ? null : 'Enter a deck name.'),
  })
  if (!name) return
  try {
    const created = await cardsService.createDeck({
      name: name.trim(),
      description: '',
      variant: 'quick',
      cards: [],
    })
    decks.value = [created, ...decks.value]
    open(created.id)
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to create deck.')
  }
}

async function copyStarter(starterId: string): Promise<void> {
  try {
    const created = await cardsService.cloneStarter(starterId)
    decks.value = [created, ...decks.value]
    toast.success(`Copied "${created.name}" to your decks.`)
    open(created.id)
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to copy starter deck.')
  }
}

async function onImported(result: ImportResult): Promise<void> {
  await loadAll()
  if (result.deck_id) open(result.deck_id)
}

function onSaved(updated: UserDeckRecord): void {
  decks.value = [updated, ...decks.value.filter((d) => d.id !== updated.id)]
}

async function onCopied(copy: UserDeckRecord): Promise<void> {
  decks.value = [copy, ...decks.value]
  toast.success(`Created your own copy "${copy.name}".`)
  open(copy.id)
}

function onDeleted(id: string): void {
  decks.value = decks.value.filter((d) => d.id !== id)
  open(OVERVIEW)
}

// After a page reload the server settings may arrive later than this view.
watch(() => configState.isTalewyrdEnabled, loadAll, { immediate: true })
</script>

<template>
  <WorkbenchShell
    title="My decks"
    subtitle="TaleClash deck builder"
    back-label="Back to the portal"
    :page-key="props.deckId || OVERVIEW"
    wide
    @back="router.push({ name: 'portal' })"
  >
    <template #nav>
      <WorkbenchNav :groups="navGroups" :active="props.deckId || OVERVIEW" @select="open" />
    </template>

    <div class="space-y-6">
      <PageHeader
        :title="currentDeck ? currentDeck.name : 'My decks'"
        description="Build TaleClash decks from the Core set, check deck legality, and track duel records."
      >
        <template #actions>
          <UiButton variant="secondary" :icon="LayoutGrid" @click="router.push({ name: 'cards' })">
            My cards
          </UiButton>
          <UiButton
            v-if="configState.isTalewyrdEnabled"
            variant="secondary"
            :icon="Library"
            @click="openLibrary()"
          >
            Browse library
          </UiButton>
          <UiButton
            v-if="configState.isTalewyrdEnabled"
            variant="secondary"
            :icon="Upload"
            @click="importOpen = true"
          >
            Import
          </UiButton>
          <UiButton
            v-if="configState.isTalewyrdEnabled"
            :icon="Plus"
            @click="createDeck"
          >
            New deck
          </UiButton>
        </template>
      </PageHeader>

      <ExperimentalNotice />

      <UiEmptyState
        v-if="!configState.isTalewyrdEnabled"
        :icon="ShieldAlert"
        title="TaleClash is disabled"
        description="An administrator can enable TaleClash under Admin console → Experimental."
      />

      <div v-else-if="loading" class="flex justify-center py-12">
        <UiSpinner />
      </div>

      <div v-else-if="currentDeck" class="space-y-6">
        <LibraryUpdateNotice
          v-if="currentUpdate"
          :update="currentUpdate"
          @view="openLibrary(currentUpdate)"
        />
        <DeckEditor
          :key="currentDeck.id"
          :deck="currentDeck"
          :cards="cards"
          :style-options="styleOptions"
          @saved="onSaved"
          @copied="onCopied"
          @deleted="onDeleted"
          @cards-updated="refreshCards"
          @export="exportOpen = true"
        />
      </div>

      <UiEmptyState
        v-else-if="props.deckId"
        :icon="Layers"
        title="Deck not found"
        description="It was deleted or belongs to another account."
      >
        <template #action>
          <UiButton size="sm" @click="open(OVERVIEW)">All decks</UiButton>
        </template>
      </UiEmptyState>

      <template v-else>
        <div class="space-y-3">
          <h2 class="wb-subheading text-wb-text">Your decks</h2>
          <UiEmptyState
            v-if="decks.length === 0"
            :icon="Layers"
            title="No custom decks yet"
            description="Create a blank deck or copy one of the starter decks below."
          />
          <div v-else class="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
            <DeckTile
              v-for="deck in decks"
              :key="deck.id"
              :title="deck.name"
              :cover-url="deck.cover.image_url"
              clickable
              @open="open(deck.id)"
            >
              <template #badges>
                <UiBadge v-if="deckUpdates.has(deck.id)" tone="info">Update</UiBadge>
                <UiBadge v-if="deck.age_rating != null">{{ formatAgeRating(deck.age_rating) }}</UiBadge>
                <UiBadge :tone="deck.validation.valid ? 'accent' : 'warn'">
                  {{ deck.validation.valid ? 'Valid' : 'Incomplete' }}
                </UiBadge>
                <PowerBadge v-if="deck.validation.total_cards > 0" :power="deck.validation.power" />
              </template>
              <p v-if="deck.description" class="wb-hint line-clamp-2">{{ deck.description }}</p>
              <p class="wb-hint">
                {{ deck.variant }} &middot;
                {{ deck.validation.total_cards }}/{{ deck.validation.expected_cards }} cards &middot;
                {{ deck.stats.wins }}W / {{ deck.stats.losses }}L
              </p>
              <p v-if="deck.credits?.author || deck.credits?.license" class="wb-hint truncate">
                <template v-if="deck.credits?.author">{{ deck.credits.author }}</template>
                <template v-if="deck.credits?.author && deck.credits?.license"> &middot; </template>
                <template v-if="deck.credits?.license">{{ deck.credits.license }}</template>
              </p>
            </DeckTile>
          </div>
        </div>

        <div class="space-y-3">
          <h2 class="wb-subheading text-wb-text">Starter decks</h2>
          <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
            <DeckTile
              v-for="starter in starterDecks"
              :key="starter.id"
              :title="starter.name"
              :cover-url="starter.cover.image_url"
            >
              <template #badges>
                <UiBadge v-if="starter.age_rating != null">{{ formatAgeRating(starter.age_rating) }}</UiBadge>
                <UiBadge tone="info">{{ starter.variant }}</UiBadge>
                <PowerBadge :power="starter.validation.power" />
              </template>
              <p class="wb-hint line-clamp-3">{{ starter.description }}</p>
              <p class="wb-hint">{{ starter.stats.wins }}W / {{ starter.stats.losses }}L</p>
              <p v-if="starter.credits?.copyright || starter.credits?.license" class="wb-hint truncate">
                <template v-if="starter.credits?.copyright">{{ starter.credits.copyright }}</template>
                <template v-if="starter.credits?.copyright && starter.credits?.license"> &middot; </template>
                <template v-if="starter.credits?.license">{{ starter.credits.license }}</template>
              </p>
              <template #actions>
                <UiButton size="sm" :icon="Copy" @click="copyStarter(starter.id)">Copy to my decks</UiButton>
              </template>
            </DeckTile>
          </div>
        </div>
      </template>

      <PackageImportModal v-model:open="importOpen" @imported="onImported" />
      <CardLibraryModal v-model:open="libraryOpen" initial-tab="deck" :target="libraryTarget" @installed="loadAll" />
      <PackageExportModal
        v-if="currentDeck"
        v-model:open="exportOpen"
        :cards="currentCards"
        :deck="currentDeck"
        @exported="loadAll"
      />
    </div>
  </WorkbenchShell>
</template>
