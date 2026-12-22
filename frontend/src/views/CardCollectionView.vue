<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowUpDown, Download, Layers, LayoutGrid, Library, List, Plus, Sparkles, Upload } from 'lucide-vue-next'
import type {
  CardCatalogItem,
  CardFilterState,
  CardSortKey,
  DeckArtQuality,
  UserDeckRecord,
} from '@/types/cards'
import { api } from '@/composables/useApi'
import { useCardArtJob } from '@/composables/useCardArtJob'
import { cardsService } from '@/services/cardsService'
import { configState } from '@/store/config'
import { defaultCardFilters, filterAndSortCards } from '@/utils/cardFilters'
import { useToast } from '@/composables/useToast'
import WorkbenchShell from '@/components/workbench/WorkbenchShell.vue'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiMenu, { type MenuItem } from '@/components/ui/UiMenu.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import CardTile from '@/components/cards/CardTile.vue'
import PowerBadge from '@/components/cards/PowerBadge.vue'
import CardFilterBar from '@/components/cards/CardFilterBar.vue'
import CardDetailModal from '@/components/cards/CardDetailModal.vue'
import CardDesignerModal from '@/components/cards/CardDesignerModal.vue'
import CardArtBatchModal from '@/components/cards/CardArtBatchModal.vue'
import CardArtJobBanner from '@/components/cards/CardArtJobBanner.vue'
import ExperimentalNotice from '@/components/cards/ExperimentalNotice.vue'
import CardLibraryModal from '@/components/cards/library/CardLibraryModal.vue'
import PackageExportModal from '@/components/cards/transfer/PackageExportModal.vue'
import PackageImportModal from '@/components/cards/transfer/PackageImportModal.vue'
import { useCardUpdates } from '@/composables/useCardUpdates'
import type { LibraryTarget } from '@/types/cardLibrary'
import type { ImportResult } from '@/types/cardPackages'

type ViewMode = 'grid-sm' | 'grid-md' | 'grid-lg' | 'table'

const STORAGE_KEY = 'tw_talewyrd_card_collection_prefs'
const router = useRouter()
const toast = useToast()

const loading = ref(true)
const cards = ref<CardCatalogItem[]>([])
const decks = ref<UserDeckRecord[]>([])
const sets = ref<string[]>([])
const keywords = ref<string[]>([])
const origins = ref<string[]>([])
const styleOptions = ref<string[]>([])
const selectedCard = ref<CardCatalogItem | null>(null)
const designerOpen = ref(false)
const editingItem = ref<CardCatalogItem | null>(null)
const artModalOpen = ref(false)
const artJob = useCardArtJob(refreshCards)
const importOpen = ref(false)
const libraryOpen = ref(false)
const exportOpen = ref(false)
const { cardUpdates, loadUpdates } = useCardUpdates()
const libraryTarget = ref<LibraryTarget | null>(null)

/** The library dialog, on one package when an update mark opened it. */
function openLibrary(target: LibraryTarget | null = null): void {
  selectedCard.value = null
  libraryTarget.value = target
  libraryOpen.value = true
}
const exportCards = ref<CardCatalogItem[]>([])

function readPrefs(): { filters: CardFilterState; viewMode: ViewMode; sortKey: CardSortKey; sortDir: 'asc' | 'desc' } {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw) {
      const parsed = JSON.parse(raw)
      return {
        filters: { ...defaultCardFilters(), ...(parsed.filters || {}) },
        viewMode: parsed.viewMode || 'grid-md',
        sortKey: parsed.sortKey || 'cost',
        sortDir: parsed.sortDir === 'desc' ? 'desc' : 'asc',
      }
    }
  } catch {
    // Ignore storage errors in private mode.
  }
  return { filters: defaultCardFilters(), viewMode: 'grid-md', sortKey: 'cost', sortDir: 'asc' }
}

const prefs = readPrefs()
const filters = ref<CardFilterState>(prefs.filters)
const viewMode = ref<ViewMode>(prefs.viewMode)
const sortKey = ref<CardSortKey>(prefs.sortKey)
const sortDir = ref<'asc' | 'desc'>(prefs.sortDir)

watch(
  [filters, viewMode, sortKey, sortDir],
  () => {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          filters: filters.value,
          viewMode: viewMode.value,
          sortKey: sortKey.value,
          sortDir: sortDir.value,
        }),
      )
    } catch {
      // Ignore storage errors.
    }
  },
  { deep: true },
)

const imageStyles = computed(() =>
  [...new Set(cards.value.map((c) => c.definition.image_style || '').filter(Boolean))].sort(),
)

const visibleCards = computed(() =>
  filterAndSortCards(cards.value, filters.value, sortKey.value, sortDir.value),
)

const missingVisibleCards = computed(() =>
  visibleCards.value.filter((c) => !c.definition.image_url),
)

const visibleOwnCards = computed(() => visibleCards.value.filter((item) => !item.readonly))

const transferMenu = computed<MenuItem[]>(() => [
  { label: 'Import cards or deck', icon: Upload, onSelect: () => { importOpen.value = true } },
  {
    label: `Export cards (${visibleOwnCards.value.length})`,
    icon: Download,
    disabled: visibleOwnCards.value.length === 0,
    onSelect: () => openExport(visibleOwnCards.value),
  },
])

function openExport(items: CardCatalogItem[]): void {
  selectedCard.value = null
  exportCards.value = items
  exportOpen.value = true
}

async function onImported(result: ImportResult): Promise<void> {
  if (result.deck_id) await router.push({ name: 'deck-edit', params: { deckId: result.deck_id } })
  else await loadAll()
}

const VIEW_OPTIONS: { value: ViewMode; label: string }[] = [
  { value: 'grid-sm', label: 'Small' },
  { value: 'grid-md', label: 'Medium' },
  { value: 'grid-lg', label: 'Large' },
  { value: 'table', label: 'Table' },
]

const gridClass = computed(() => {
  if (viewMode.value === 'grid-sm') return 'grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 xl:grid-cols-6'
  if (viewMode.value === 'grid-lg') return 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3'
  return 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-4'
})

const tileSize = computed<'sm' | 'md' | 'lg'>(() => {
  if (viewMode.value === 'grid-sm') return 'sm'
  if (viewMode.value === 'grid-lg') return 'lg'
  return 'md'
})

function toggleSort(key: CardSortKey): void {
  if (sortKey.value === key) {
    sortDir.value = sortDir.value === 'asc' ? 'desc' : 'asc'
  } else {
    sortKey.value = key
    sortDir.value = 'asc'
  }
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
    sets.value = cardRes.sets
    keywords.value = cardRes.keywords
    origins.value = cardRes.origins
    if (selectedCard.value) {
      selectedCard.value = cards.value.find((c) => c.id === selectedCard.value?.id) || null
    }
  } catch {
    // Keep existing card catalog on transient refresh errors.
  }
}

async function startMissingArtJob(options: {
  imageStyle: string | null
  quality: DeckArtQuality
}): Promise<void> {
  const cardIds = missingVisibleCards.value.map((c) => c.id)
  if (await artJob.start(cardIds, options)) artModalOpen.value = false
}

function openCreateDesigner(): void {
  editingItem.value = null
  designerOpen.value = true
}

function openEditDesigner(item: CardCatalogItem): void {
  selectedCard.value = null
  editingItem.value = item
  designerOpen.value = true
}

async function duplicateAndEdit(item: CardCatalogItem): Promise<void> {
  try {
    const copy = await cardsService.duplicateCard(item.id)
    selectedCard.value = null
    await loadAll()
    editingItem.value = cards.value.find((c) => c.id === copy.id) || copy
    designerOpen.value = true
    toast.success(`Created editable copy "${copy.definition.name}".`)
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to duplicate card.')
  }
}

async function onCardSaved(): Promise<void> {
  await loadAll()
}

async function onCardDeleted(): Promise<void> {
  selectedCard.value = null
  await loadAll()
}

async function loadAll(): Promise<void> {
  if (!configState.isTalewyrdEnabled) {
    loading.value = false
    return
  }
  loading.value = true
  void loadUpdates()
  try {
    const [cardRes, deckRes] = await Promise.all([
      cardsService.listCards(),
      cardsService.listDecks(),
      loadStyles(),
    ])
    cards.value = cardRes.cards
    sets.value = cardRes.sets
    keywords.value = cardRes.keywords
    origins.value = cardRes.origins
    decks.value = deckRes.decks
    if (selectedCard.value) {
      selectedCard.value = cards.value.find((c) => c.id === selectedCard.value?.id) || null
    }
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to load cards.')
  } finally {
    loading.value = false
  }
}

// After a page reload the server settings may arrive later than this view.
watch(
  () => configState.isTalewyrdEnabled,
  async (enabled) => {
    await loadAll()
    if (enabled) await artJob.syncInitialStatus()
  },
  { immediate: true },
)
</script>

<template>
  <WorkbenchShell
    title="My cards"
    subtitle="TaleClash collection"
    back-label="Back to the portal"
    page-key="cards"
    @back="router.push({ name: 'portal' })"
  >
    <div class="space-y-6">
      <PageHeader
        title="My cards"
        description="Browse the TaleClash Core base set, design your own cards and see which decks use each card."
      >
        <template #actions>
          <UiButton
            v-if="configState.isTalewyrdEnabled"
            :icon="Plus"
            @click="openCreateDesigner"
          >
            New card
          </UiButton>
          <UiButton
            v-if="configState.isTalewyrdEnabled"
            variant="ai"
            :icon="Sparkles"
            :disabled="missingVisibleCards.length === 0 || artJob.isRunning.value"
            @click="artModalOpen = true"
          >
            {{
              artJob.isRunning.value
                ? 'Generating images…'
                : `Generate missing images (${missingVisibleCards.length})`
            }}
          </UiButton>
          <UiButton variant="secondary" :icon="Layers" @click="router.push({ name: 'decks' })">
            My decks
          </UiButton>
          <UiButton
            v-if="configState.isTalewyrdEnabled"
            variant="secondary"
            :icon="Library"
            @click="openLibrary()"
          >
            Browse library
          </UiButton>
          <UiMenu v-if="configState.isTalewyrdEnabled" :items="transferMenu" label="Import and export" />
        </template>
      </PageHeader>

      <ExperimentalNotice />

      <UiEmptyState
        v-if="!configState.isTalewyrdEnabled"
        :icon="LayoutGrid"
        title="TaleClash is disabled"
        description="An administrator can enable TaleClash under Admin console → Experimental."
      />

      <template v-else>
        <CardFilterBar
          v-model="filters"
          :sets="sets"
          :keywords="keywords"
          :origins="origins"
          :image-styles="imageStyles"
        />

        <CardArtJobBanner
          v-if="artJob.showBanner.value && artJob.job.value"
          :job="artJob.job.value"
          @cancel="artJob.cancel"
          @dismiss="artJob.dismiss"
        />

        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="wb-body text-wb-muted">
            Showing <strong class="text-wb-text">{{ visibleCards.length }}</strong> of {{ cards.length }} cards
          </div>
          <UiSegmented v-model="viewMode" :options="VIEW_OPTIONS" label="Card view mode" />
        </div>

        <div v-if="loading" class="flex justify-center py-12">
          <UiSpinner />
        </div>

        <UiEmptyState
          v-else-if="visibleCards.length === 0"
          :icon="List"
          title="No cards match these filters"
          description="Try clearing or adjusting one of your filter criteria."
        />

        <div v-else-if="viewMode === 'table'" class="overflow-x-auto rounded-xl border border-wb-line bg-wb-surface">
          <table class="w-full text-left border-collapse">
            <thead>
              <tr class="border-b border-wb-line text-wb-muted wb-label">
                <th class="px-3 py-2.5">
                  <UiButton variant="ghost" size="sm" :icon="ArrowUpDown" @click="toggleSort('name')">Name</UiButton>
                </th>
                <th class="px-3 py-2.5">
                  <UiButton variant="ghost" size="sm" :icon="ArrowUpDown" @click="toggleSort('kind')">Kind</UiButton>
                </th>
                <th class="px-3 py-2.5">
                  <UiButton variant="ghost" size="sm" :icon="ArrowUpDown" @click="toggleSort('cost')">Cost</UiButton>
                </th>
                <th class="px-3 py-2.5">
                  <UiButton variant="ghost" size="sm" :icon="ArrowUpDown" @click="toggleSort('might')">Might</UiButton>
                </th>
                <th class="px-3 py-2.5">
                  <UiButton variant="ghost" size="sm" :icon="ArrowUpDown" @click="toggleSort('endurance')">End.</UiButton>
                </th>
                <th class="px-3 py-2.5">
                  <UiButton variant="ghost" size="sm" :icon="ArrowUpDown" @click="toggleSort('rarity')">Rarity</UiButton>
                </th>
                <th class="px-3 py-2.5">
                  <UiButton variant="ghost" size="sm" :icon="ArrowUpDown" @click="toggleSort('power')">Power</UiButton>
                </th>
                <th class="px-3 py-2.5">Decks</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="item in visibleCards"
                :key="item.id"
                class="border-b border-wb-line last:border-b-0 hover:bg-wb-raised cursor-pointer"
                @click="selectedCard = item"
              >
                <td class="px-3 py-2.5 wb-label text-wb-text">
                  {{ item.definition.name }}
                  <UiBadge v-if="cardUpdates.has(item.id)" tone="info">Update</UiBadge>
                </td>
                <td class="px-3 py-2.5 wb-hint text-wb-muted">{{ item.definition.kind }}</td>
                <td class="px-3 py-2.5 wb-label text-wb-accent">{{ item.definition.cost }}</td>
                <td class="px-3 py-2.5 wb-hint text-wb-text">{{ item.definition.kind === 'FIGHTER' ? item.definition.might : '-' }}</td>
                <td class="px-3 py-2.5 wb-hint text-wb-text">{{ item.definition.kind === 'FIGHTER' ? item.definition.endurance : '-' }}</td>
                <td class="px-3 py-2.5"><UiBadge tone="neutral">{{ item.definition.rarity }}</UiBadge></td>
                <td class="px-3 py-2.5"><PowerBadge :power="item.budget.power" /></td>
                <td class="px-3 py-2.5 wb-hint text-wb-muted">{{ item.used_in_decks.length }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-else class="grid gap-3" :class="gridClass">
          <CardTile
            v-for="item in visibleCards"
            :key="item.id"
            :card="item.definition"
            :size="tileSize"
            :update-available="cardUpdates.has(item.id)"
            @click="selectedCard = item"
          />
        </div>
      </template>

      <CardDetailModal
        :item="selectedCard"
        :decks="decks"
        :update="cardUpdates.get(selectedCard?.id ?? '') ?? null"
        @view-update="openLibrary"
        @close="selectedCard = null"
        @updated="loadAll"
        @edit="openEditDesigner"
        @duplicate="duplicateAndEdit"
        @export="openExport([$event])"
        @deleted="onCardDeleted"
      />

      <CardDesignerModal
        v-model:open="designerOpen"
        :item="editingItem"
        :style-options="styleOptions"
        @saved="onCardSaved"
        @copy="duplicateAndEdit"
      />

      <CardLibraryModal v-model:open="libraryOpen" initial-tab="cards" :target="libraryTarget" @installed="loadAll" />
      <PackageImportModal v-model:open="importOpen" @imported="onImported" />
      <PackageExportModal v-model:open="exportOpen" :cards="exportCards" @exported="refreshCards" />

      <CardArtBatchModal
        v-model:open="artModalOpen"
        :filtered-count="visibleCards.length"
        :missing-count="missingVisibleCards.length"
        :style-options="styleOptions"
        :starting="artJob.starting.value"
        @confirm="startMissingArtJob"
      />
    </div>
  </WorkbenchShell>
</template>
