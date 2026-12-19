<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Download, PackageOpen, RefreshCw, Swords } from 'lucide-vue-next'
import type { LibraryPackageKind, LibraryTarget } from '@/types/cardLibrary'
import type { ImportResult } from '@/types/cardPackages'
import { useCardLibrary } from '@/composables/useCardLibrary'
import { defaultLibraryFilters, filterPackages, packageLanguages } from '@/utils/cardLibrary'
import { changesCollection, resultText } from '@/utils/cardPackages'
import { formatAgeRating } from '@/utils/contentRating'
import PackageImportPlan from '@/components/cards/transfer/PackageImportPlan.vue'
import LibraryFilterBar from '@/components/cards/library/LibraryFilterBar.vue'
import LibraryPackageDetails from '@/components/cards/library/LibraryPackageDetails.vue'
import LibraryPackageTile from '@/components/cards/library/LibraryPackageTile.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import UiTabs from '@/components/ui/UiTabs.vue'

/** Browses the card sources: the packages of a source, one package, and the install question. */
const open = defineModel<boolean>('open', { required: true })

const props = defineProps<{
  initialTab: LibraryPackageKind
  /** Opens this package instead of the list, e.g. from an update mark. */
  target?: LibraryTarget | null
}>()
const emit = defineEmits<{ installed: [result: ImportResult] }>()

const router = useRouter()
const lib = useCardLibrary((result) => emit('installed', result))
const { catalog, decisions, details, error, finished, installingId, opened, plan, planned } = lib

const tab = ref<LibraryPackageKind>(props.initialTab)
const filters = ref(defaultLibraryFilters())

const packages = computed(() => catalog.value?.packages ?? [])
const visible = computed(() => filterPackages(packages.value, tab.value, filters.value))
const tabs = computed(() => [
  { id: 'deck' as const, label: 'Decks', count: count('deck') },
  { id: 'cards' as const, label: 'Card packs', count: count('cards') },
])
const sourceOptions = computed(() =>
  lib.sources.value.map((source) => ({ value: source.id, label: source.name })),
)
const ratingNotice = computed(() => {
  const hidden = catalog.value?.rating_hidden ?? 0
  if (hidden === 0) return ''
  const subject = hidden === 1 ? 'One package is' : `${hidden} packages are`
  return `${subject} not shown: this server allows ratings up to ${formatAgeRating(catalog.value?.max_age_rating)}.`
})
const canConfirm = computed(() => plan.value !== null && changesCollection(plan.value, decisions.value))

function count(kind: LibraryPackageKind): number {
  return packages.value.filter((item) => item.kind === kind).length
}

watch(open, (isOpen) => {
  if (!isOpen) return
  tab.value = props.initialTab
  filters.value = defaultLibraryFilters()
  void lib.start(props.target)
})

function openDeck(deckId: string): void {
  open.value = false
  void router.push({ name: 'deck-edit', params: { deckId } })
}

function playDuel(deckId: string): void {
  open.value = false
  void router.push({ name: 'portal', query: { duel: deckId } })
}
</script>

<template>
  <UiModal
    v-model:open="open"
    title="Card library"
    :description="catalog?.description || 'Decks and card packs from the sources of this server.'"
    size="xl"
    :persistent="lib.busy.value"
  >
    <div class="space-y-5">
      <UiNotice v-if="error" tone="danger">{{ error }}</UiNotice>

      <PackageImportPlan
        v-if="plan"
        v-model:decisions="decisions"
        :plan="plan"
        :disabled="lib.busy.value"
      />

      <LibraryPackageDetails v-else-if="opened" :item="opened" :details="details" :failed="error !== ''" />

      <template v-else>
        <UiNotice v-if="finished" tone="success">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <span>{{ finished.title }}: {{ resultText(finished.result) }}</span>
            <span v-if="finished.result.deck_id" class="flex flex-wrap gap-2">
              <UiButton size="sm" @click="openDeck(finished.result.deck_id)">Open deck</UiButton>
              <UiButton
                v-if="finished.playableDeckId"
                size="sm"
                variant="primary"
                :icon="Swords"
                @click="playDuel(finished.playableDeckId)"
              >
                Play a duel
              </UiButton>
            </span>
          </div>
        </UiNotice>

        <div class="flex items-center gap-3">
          <UiTabs v-model="tab" :tabs="tabs" label="Package type" class="min-w-0 flex-1" />
          <UiSelect
            v-if="sourceOptions.length > 1"
            class="w-48"
            aria-label="Source"
            :model-value="lib.selectedSourceId.value"
            :options="sourceOptions"
            :disabled="lib.busy.value"
            @update:model-value="lib.changeSource(String($event))"
          />
          <UiIconButton
            :icon="RefreshCw"
            label="Refresh"
            :disabled="lib.loading.value || lib.busy.value"
            @click="lib.loadCatalog(true)"
          />
        </div>

        <UiNotice v-if="lib.sourcesError.value" tone="warn">{{ lib.sourcesError.value }}</UiNotice>
        <UiNotice v-if="catalog?.stale" tone="warn">
          The source does not answer. You see its last known packages.
        </UiNotice>

        <div v-if="lib.loading.value && !catalog" class="flex items-center justify-center gap-3 py-12" role="status">
          <UiSpinner />
          <span class="wb-body">Loading the library...</span>
        </div>

        <template v-else-if="catalog">
          <LibraryFilterBar
            v-if="count(tab) > 0"
            v-model="filters"
            :tab="tab"
            :languages="packageLanguages(packages)"
          />
          <div v-if="visible.length > 0" class="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3">
            <LibraryPackageTile
              v-for="item in visible"
              :key="item.id"
              :item="item"
              :installing="installingId === item.id"
              :disabled="lib.busy.value"
              @details="lib.openPackage(item)"
              @install="lib.install(item)"
              @open-deck="openDeck"
            />
          </div>
          <UiEmptyState
            v-else
            :icon="PackageOpen"
            :title="count(tab) > 0 ? 'Nothing matches' : tab === 'deck' ? 'No decks here yet' : 'No card packs here yet'"
            :description="count(tab) > 0 ? 'Change the search or the filters.' : 'Try the other tab, or another source.'"
          />
          <p v-if="ratingNotice" class="wb-hint">{{ ratingNotice }}</p>
        </template>
      </template>
    </div>

    <template #footer>
      <template v-if="plan">
        <UiButton variant="ghost" :disabled="lib.busy.value" @click="lib.closePlan">Back</UiButton>
        <UiButton
          variant="primary"
          :icon="Download"
          :loading="lib.busy.value"
          :disabled="!canConfirm"
          @click="lib.confirmPlan"
        >
          {{ planned?.update_available ? 'Update' : 'Install' }}
        </UiButton>
      </template>
      <template v-else-if="opened">
        <UiButton variant="ghost" :icon="ArrowLeft" :disabled="lib.busy.value" @click="lib.closePackage">
          Back
        </UiButton>
        <UiButton
          v-if="opened.installed && opened.deck_id"
          :disabled="lib.busy.value"
          @click="openDeck(opened.deck_id)"
        >
          Open deck
        </UiButton>
        <UiButton
          v-if="opened.update_available || !opened.installed"
          variant="primary"
          :icon="opened.update_available ? RefreshCw : Download"
          :loading="lib.busy.value"
          :disabled="!details"
          @click="lib.install(opened)"
        >
          {{ opened.update_available ? 'Update' : 'Install' }}
        </UiButton>
      </template>
      <UiButton v-else variant="ghost" :disabled="lib.busy.value" @click="open = false">Close</UiButton>
    </template>
  </UiModal>
</template>
