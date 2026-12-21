<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Copy, Download, Pencil, Plus, Trash2 } from 'lucide-vue-next'
import type { LibraryUpdate } from '@/types/cardLibrary'
import type { CardCatalogItem, UserDeckRecord } from '@/types/cards'
import { cardsService } from '@/services/cardsService'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { describeKeyword } from '@/utils/cardGlossary'
import { provenanceBadges } from '@/utils/cardProvenance'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiSection from '@/components/ui/UiSection.vue'
import CardAbilityBadge from '@/components/cards/CardAbilityBadge.vue'
import CardAbilityTag from '@/components/cards/CardAbilityTag.vue'
import CardTile from '@/components/cards/CardTile.vue'
import PowerBadge from '@/components/cards/PowerBadge.vue'
import LibraryUpdateNotice from '@/components/cards/library/LibraryUpdateNotice.vue'

const props = defineProps<{
  item: CardCatalogItem | null
  decks: UserDeckRecord[]
  update?: LibraryUpdate | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'updated'): void
  (e: 'viewUpdate', update: LibraryUpdate): void
  (e: 'edit', item: CardCatalogItem): void
  (e: 'duplicate', item: CardCatalogItem): void
  (e: 'export', item: CardCatalogItem): void
  (e: 'deleted', cardId: string): void
}>()

const confirm = useConfirm()
const toast = useToast()
const selectedDeckIds = ref<string[]>([])
const isAdding = ref(false)
const isDeleting = ref(false)

const openDecks = computed(() => props.decks.filter((deck) => !deck.locked))
const keywordInfos = computed(() =>
  (props.item?.definition.keywords ?? []).map((kw) => describeKeyword(kw)),
)
watch(
  () => props.item,
  () => {
    selectedDeckIds.value = []
  },
)

function toggleDeck(deckId: string, checked: boolean): void {
  if (checked) {
    selectedDeckIds.value = [...new Set([...selectedDeckIds.value, deckId])]
  } else {
    selectedDeckIds.value = selectedDeckIds.value.filter((id) => id !== deckId)
  }
}

async function addToSelectedDecks(): Promise<void> {
  if (!props.item || selectedDeckIds.value.length === 0) return
  isAdding.value = true
  try {
    const res = await cardsService.addCardToDecks(props.item.id, selectedDeckIds.value)
    const added = res.results.filter((r) => r.added).length
    const skipped = res.results.filter((r) => !r.added)
    if (added > 0) {
      toast.success(`Added to ${added} deck${added === 1 ? '' : 's'}.`)
    }
    for (const s of skipped) {
      toast.error(`${s.deck_name}: ${s.reason || 'Could not add card.'}`)
    }
    selectedDeckIds.value = []
    emit('updated')
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to add card to decks.')
  } finally {
    isAdding.value = false
  }
}

async function deleteCurrentCard(): Promise<void> {
  if (!props.item || props.item.readonly || isDeleting.value) return
  const deckCount = props.item.used_in_decks.length
  const deckWarning =
    deckCount > 0
      ? ` It will also be removed from ${deckCount} deck${deckCount === 1 ? '' : 's'}.`
      : ''
  const ok = await confirm({
    title: 'Delete custom card',
    message: `Delete "${props.item.definition.name}" permanently?${deckWarning}`,
    confirmLabel: 'Delete',
    danger: true,
  })
  if (!ok) return

  isDeleting.value = true
  try {
    const id = props.item.id
    await cardsService.deleteCard(id)
    toast.success('Card deleted.')
    emit('deleted', id)
    emit('close')
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to delete card.')
  } finally {
    isDeleting.value = false
  }
}
</script>

<template>
  <UiModal
    :open="Boolean(item)"
    :title="item?.definition.name || 'Card details'"
    size="lg"
    @close="emit('close')"
  >
    <div v-if="item" class="grid grid-cols-1 md:grid-cols-2 gap-6">
      <div class="space-y-3">
        <CardTile :card="item.definition" size="lg" :interactive="false" />
        <p v-if="item.definition.flavor" class="wb-body italic text-wb-muted">
          &ldquo;{{ item.definition.flavor }}&rdquo;
        </p>
      </div>

      <div class="space-y-5">
        <LibraryUpdateNotice v-if="update" :update="update" @view="emit('viewUpdate', update)" />
        <UiSection title="Card info">
          <div class="flex flex-wrap gap-2">
            <UiBadge tone="neutral">Set: {{ item.definition.set_id }}</UiBadge>
            <UiBadge tone="neutral">Origin: {{ item.definition.origin }}</UiBadge>
            <UiBadge tone="neutral">v{{ item.definition.version || '1.0' }}</UiBadge>
            <UiBadge v-if="item.definition.author" tone="neutral">
              Author: {{ item.definition.author }}
            </UiBadge>
            <UiBadge v-for="badge in provenanceBadges(item)" :key="badge.label" :tone="badge.tone">
              {{ badge.label }}
            </UiBadge>
            <PowerBadge :power="item.budget.power" verbose />
          </div>
          <p v-if="item.locked" class="wb-hint text-wb-muted mt-2">
            Originals cannot be changed. To make your own version, create a copy.
          </p>
          <p v-if="item.definition.copyright" class="wb-hint text-wb-muted mt-2">
            {{ item.definition.copyright }}
          </p>
          <p v-if="item.definition.license" class="wb-hint text-wb-muted mt-1">
            License:
            <a
              v-if="item.definition.license_url"
              :href="item.definition.license_url"
              target="_blank"
              rel="noopener noreferrer"
              class="underline hover:text-wb-strong"
            >{{ item.definition.license }}</a>
            <template v-else>{{ item.definition.license }}</template>
          </p>
        </UiSection>

        <UiSection
          v-if="keywordInfos.length > 0 || item.definition.abilities.length > 0"
          title="Keywords & abilities"
        >
          <p class="wb-hint text-wb-muted mb-2">
            Hover an ability or keyword for a short rules explanation.
          </p>
          <div class="flex flex-wrap gap-2">
            <CardAbilityBadge
              v-for="kw in keywordInfos"
              :key="`kw-${kw.key}-${kw.label}`"
              :label="kw.label"
              :title="kw.label"
              :description="kw.description"
              tone="info"
            />
            <CardAbilityTag v-for="(ab, idx) in item.definition.abilities" :key="`ab-${idx}`" :ability="ab" />
          </div>
        </UiSection>

        <UiSection title="Used in decks">
          <div v-if="item.used_in_decks.length === 0" class="wb-hint text-wb-muted">
            Not included in any of your decks yet.
          </div>
          <div v-else class="flex flex-wrap gap-2">
            <UiBadge v-for="d in item.used_in_decks" :key="d.id" tone="accent">
              {{ d.name }}
            </UiBadge>
          </div>
        </UiSection>

        <UiSection title="Add to decks">
          <div v-if="openDecks.length === 0" class="wb-hint text-wb-muted">
            Create a deck in &ldquo;My decks&rdquo; first to add cards directly.
          </div>
          <div v-else class="space-y-2">
            <div class="max-h-40 overflow-y-auto space-y-1.5 pr-1">
              <UiCheckbox
                v-for="deck in openDecks"
                :key="deck.id"
                :model-value="selectedDeckIds.includes(deck.id)"
                :label="`${deck.name} (${deck.validation.total_cards}/${deck.validation.expected_cards})`"
                @update:model-value="(val) => toggleDeck(deck.id, Boolean(val))"
              />
            </div>
            <UiButton
              size="sm"
              :icon="Plus"
              :disabled="selectedDeckIds.length === 0"
              :loading="isAdding"
              @click="addToSelectedDecks"
            >
              Add copy to selected
            </UiButton>
          </div>
        </UiSection>
      </div>
    </div>

    <template v-if="item" #footer>
      <div class="flex flex-wrap items-center justify-between gap-2 w-full">
        <div>
          <UiButton
            v-if="!item.readonly"
            variant="ghost"
            size="sm"
            :icon="Trash2"
            :loading="isDeleting"
            @click="deleteCurrentCard"
          >
            Delete
          </UiButton>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <UiButton
            v-if="!item.readonly"
            variant="secondary"
            size="sm"
            :icon="Download"
            :disabled="isDeleting"
            @click="emit('export', item)"
          >
            Export
          </UiButton>
          <UiButton
            variant="secondary"
            size="sm"
            :icon="Copy"
            :disabled="isDeleting"
            @click="emit('duplicate', item)"
          >
            {{ item.locked ? 'Make an own copy' : 'Duplicate' }}
          </UiButton>
          <UiButton
            v-if="!item.locked || item.art_editable"
            size="sm"
            :icon="Pencil"
            :disabled="isDeleting"
            @click="emit('edit', item)"
          >
            {{ item.locked ? 'Change picture' : 'Edit' }}
          </UiButton>
        </div>
      </div>
    </template>
  </UiModal>
</template>
