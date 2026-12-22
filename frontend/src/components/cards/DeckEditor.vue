<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { AlertCircle, CheckCircle2, Copy, Download, Trash2 } from 'lucide-vue-next'
import type {
  CardCatalogItem,
  DeckValidationResult,
  RulesVariant,
  UserDeckRecord,
} from '@/types/cards'
import { cardsService } from '@/services/cardsService'
import { cloneValue, useDraft } from '@/composables/useDraft'
import { useDeckCardEditor } from '@/composables/useDeckCardEditor'
import { useToast } from '@/composables/useToast'
import { sourceText } from '@/utils/cardProvenance'
import { coverChoice, validCoverChoice } from '@/utils/deckCover'
import { isLicenseUrl } from '@/utils/licensePresets'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'
import CardDesignerModal from '@/components/cards/CardDesignerModal.vue'
import CardTile from '@/components/cards/CardTile.vue'
import CreditsFields from '@/components/cards/CreditsFields.vue'
import PowerBadge from '@/components/cards/PowerBadge.vue'
import DeckArtPanel from '@/components/cards/DeckArtPanel.vue'
import DeckCoverPanel from '@/components/cards/DeckCoverPanel.vue'
import DeckCurveCharts from '@/components/cards/DeckCurveCharts.vue'
import DeckDeleteModal from '@/components/cards/DeckDeleteModal.vue'
import DeckListRow from '@/components/cards/DeckListRow.vue'

const props = defineProps<{
  deck: UserDeckRecord
  cards: CardCatalogItem[]
  styleOptions: string[]
}>()

const emit = defineEmits<{
  (e: 'saved', deck: UserDeckRecord): void
  (e: 'copied', deck: UserDeckRecord): void
  (e: 'deleted', deckId: string): void
  (e: 'cardsUpdated'): void
  (e: 'export'): void
}>()

const deleteOpen = ref(false)
const isCopying = ref(false)
/** An installed original; its artwork style is only used for personal pictures and not saved. */
const locked = computed(() => Boolean(props.deck.locked))
const personalStyle = ref<string | null>(props.deck.image_style || null)
const toast = useToast()

const { draft, isDirty, changedCount, isSaving, reset, commit } = useDraft(() => ({
  name: props.deck.name,
  description: props.deck.description,
  variant: props.deck.variant,
  image_style: props.deck.image_style || null,
  cards: cloneValue(props.deck.cards),
  cover: coverChoice(props.deck.cover),
  credits: {
    author: props.deck.credits?.author || '',
    copyright: props.deck.credits?.copyright || '',
    license: props.deck.credits?.license || '',
    license_url: props.deck.credits?.license_url || '',
  },
}))

const poolSearch = ref('')
const poolKind = ref('')
const liveValidation = ref<DeckValidationResult>(props.deck.validation)
const isDraggingCard = ref(false)
let validateTimer: number | null = null

const cardMap = computed(() => {
  const map = new Map<string, CardCatalogItem>()
  for (const item of props.cards) map.set(item.id, item)
  return map
})

const filteredPool = computed(() => {
  const q = poolSearch.value.trim().toLowerCase()
  return props.cards.filter((item) => {
    if (poolKind.value && item.definition.kind !== poolKind.value) return false
    if (!q) return true
    return (
      item.definition.name.toLowerCase().includes(q) ||
      item.definition.rules_text.toLowerCase().includes(q)
    )
  })
})

const deckEntries = computed(() =>
  draft.value.cards
    .map((entry) => ({
      ...entry,
      item: cardMap.value.get(entry.card_id) || null,
    }))
    .sort((a, b) => {
      const ca = a.item?.definition.cost ?? 99
      const cb = b.item?.definition.cost ?? 99
      if (ca !== cb) return ca - cb
      return (a.item?.definition.name || a.card_id).localeCompare(
        b.item?.definition.name || b.card_id,
      )
    }),
)

const VARIANT_OPTIONS: { value: RulesVariant; label: string }[] = [
  { value: 'standard', label: 'Standard (30 cards, 20 Vitality)' },
  { value: 'quick', label: 'Quick match (15 cards, 12 Vitality)' },
]

const KIND_OPTIONS = [
  { value: '', label: 'All kinds' },
  { value: 'FIGHTER', label: 'Fighters' },
  { value: 'TRICK', label: 'Tricks' },
  { value: 'SEAL', label: 'Seals' },
]

function scheduleValidation(): void {
  if (validateTimer !== null) window.clearTimeout(validateTimer)
  validateTimer = window.setTimeout(async () => {
    try {
      liveValidation.value = await cardsService.validateDeck(cloneValue(draft.value))
    } catch {
      // Keep last known validation during transient errors.
    }
  }, 200)
}

watch(
  () => [draft.value.variant, draft.value.cards],
  scheduleValidation,
  { deep: true },
)

function copyCount(cardId: string): number {
  return draft.value.cards.find((e) => e.card_id === cardId)?.count || 0
}

function addCard(cardId: string): void {
  if (locked.value) return
  const existing = draft.value.cards.find((e) => e.card_id === cardId)
  if (existing) {
    if (existing.count >= 2) {
      toast.info('Maximum 2 copies per card.')
      return
    }
    existing.count += 1
  } else {
    draft.value.cards.push({ card_id: cardId, count: 1 })
  }
}

function removeCard(cardId: string): void {
  const existing = draft.value.cards.find((e) => e.card_id === cardId)
  if (!existing) return
  if (existing.count > 1) {
    existing.count -= 1
  } else {
    draft.value.cards = draft.value.cards.filter((e) => e.card_id !== cardId)
  }
}

const cardEditor = useDeckCardEditor((fromId, copy) => {
  const entry = draft.value.cards.find((e) => e.card_id === fromId)
  if (entry) entry.card_id = copy.id
  emit('cardsUpdated')
})

function setArtStyle(style: string | null): void {
  if (locked.value) personalStyle.value = style
  else draft.value.image_style = style
}

function onCardEdited(): void {
  emit('cardsUpdated')
  scheduleValidation()
}

function onDragStart(event: DragEvent, cardId: string): void {
  event.dataTransfer?.setData('text/plain', cardId)
  isDraggingCard.value = true
}

function onDragEnd(): void {
  isDraggingCard.value = false
}

function onDropCard(event: DragEvent): void {
  isDraggingCard.value = false
  const cardId = event.dataTransfer?.getData('text/plain')
  if (cardId) addCard(cardId)
}

async function copyDeck(): Promise<void> {
  isCopying.value = true
  try {
    emit('copied', await cardsService.duplicateDeck(props.deck.id))
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to copy the deck.')
  } finally {
    isCopying.value = false
  }
}

async function save(): Promise<void> {
  if (!draft.value.name.trim()) {
    toast.error('Enter a deck name.')
    return
  }
  if (!isLicenseUrl(draft.value.credits.license_url)) {
    toast.error('Enter a valid license URL starting with http:// or https://.')
    return
  }
  try {
    let saved: UserDeckRecord | null = null
    await commit(async (value) => {
      saved = await cardsService.updateDeck(props.deck.id, {
        ...cloneValue(value),
        cover: validCoverChoice(value.cover, value.cards),
      })
    })
    if (saved) {
      liveValidation.value = (saved as UserDeckRecord).validation
      toast.success('Deck saved.')
      emit('saved', saved)
    }
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to save deck.')
  }
}
</script>

<template>
  <div class="space-y-6">
    <UiNotice v-if="locked" tone="info" title="This deck is an original">
      It stays as its author released it. To change it, make a copy.
      <template #action>
        <UiButton variant="secondary" size="sm" :icon="Copy" :loading="isCopying" @click="copyDeck">
          Make an own copy
        </UiButton>
      </template>
    </UiNotice>

    <UiCard :title="draft.name || 'Untitled deck'">
      <template #actions>
        <div class="flex flex-wrap items-center gap-2">
          <UiBadge v-if="locked" tone="info">Original</UiBadge>
          <UiBadge v-if="deck.credits?.based_on">Based on {{ sourceText(deck.credits.based_on) }}</UiBadge>
          <UiBadge v-if="deck.release">v{{ deck.release }}</UiBadge>
          <UiBadge :tone="liveValidation.valid ? 'accent' : 'warn'">
            {{ liveValidation.total_cards }} / {{ liveValidation.expected_cards }} cards
          </UiBadge>
          <PowerBadge v-if="liveValidation.total_cards > 0" :power="liveValidation.power" verbose />
          <span v-if="isDirty" class="wb-hint">Save to export</span>
          <UiButton
            variant="ghost"
            size="sm"
            :icon="Download"
            :disabled="isDirty || deck.cards.length === 0"
            @click="emit('export')"
          >
            Export
          </UiButton>
          <UiButton variant="ghost" size="sm" :icon="Trash2" @click="deleteOpen = true">Delete</UiButton>
        </div>
      </template>

      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <UiField label="Deck name">
          <UiInput v-model="draft.name" :disabled="locked" placeholder="e.g. Ember Aggro" />
        </UiField>
        <UiField label="Rules variant">
          <UiSelect v-model="draft.variant" :disabled="locked" :options="VARIANT_OPTIONS" />
        </UiField>
        <UiField label="Description" class="md:col-span-2">
          <UiTextarea
            v-model="draft.description"
            :rows="2"
            :disabled="locked"
            placeholder="Optional notes about the deck strategy."
          />
        </UiField>
      </div>
      <div class="mt-5 space-y-3 border-t border-wb-line pt-5">
        <div>
          <h3 class="wb-subheading text-wb-text">Credits</h3>
          <p class="wb-hint">Author, copyright and license for this deck. Pre-filled when you export it.</p>
        </div>
        <CreditsFields v-model="draft.credits" :disabled="locked" />
      </div>
    </UiCard>

    <DeckCoverPanel
      v-if="!locked"
      v-model:cover="draft.cover"
      :saved="deck.cover"
      :name="draft.name"
      :description="draft.description"
      :cards="draft.cards"
      :catalog="cards"
      :image-style="draft.image_style"
    />

    <DeckArtPanel
      :image-style="locked ? personalStyle : draft.image_style"
      :deck-id="deck.id"
      :cards="draft.cards"
      :catalog="cards"
      :style-options="styleOptions"
      @update:image-style="setArtStyle"
      @cards-updated="emit('cardsUpdated')"
    />

    <DeckCurveCharts :validation="liveValidation" />

    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      <UiCard v-if="!locked" title="Card pool" class="lg:col-span-7">
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4">
          <UiInput v-model="poolSearch" placeholder="Search cards..." class="sm:col-span-2" />
          <UiSelect v-model="poolKind" :options="KIND_OPTIONS" />
        </div>
        <div class="grid grid-cols-2 sm:grid-cols-3 gap-3 max-h-[540px] overflow-y-auto pr-1">
          <div
            v-for="item in filteredPool"
            :key="item.id"
            draggable="true"
            class="relative group"
            @dragstart="onDragStart($event, item.id)"
            @dragend="onDragEnd"
            @click="addCard(item.id)"
          >
            <CardTile :card="item.definition" size="sm" />
            <span
              v-if="copyCount(item.id) > 0"
              class="absolute top-2 right-12 rounded-md bg-wb-accent text-white px-1.5 py-0.5 wb-hint"
            >
              x{{ copyCount(item.id) }}
            </span>
          </div>
        </div>
      </UiCard>

      <div :class="locked ? 'lg:col-span-12' : 'lg:col-span-5'" class="space-y-4">
        <UiCard title="Deck list">
          <div
            class="rounded-md border border-dashed p-2 min-h-[220px] max-h-[380px] overflow-y-auto space-y-1.5 transition-colors"
            :class="isDraggingCard ? 'border-wb-accent bg-wb-accent-soft' : 'border-wb-line bg-wb-canvas'"
            @dragover.prevent
            @drop.prevent="onDropCard"
          >
            <div v-if="deckEntries.length === 0" class="wb-hint text-wb-muted text-center py-10">
              Click or drag cards from the pool to build your deck.
            </div>
            <DeckListRow
              v-for="entry in deckEntries"
              :key="entry.card_id"
              :card-id="entry.card_id"
              :count="entry.count"
              :item="entry.item"
              :locked="locked"
              :busy="cardEditor.copying.value"
              @edit="cardEditor.edit"
              @add="addCard(entry.card_id)"
              @remove="removeCard(entry.card_id)"
            />
          </div>

          <div class="mt-3 space-y-1.5">
            <div
              v-if="liveValidation.valid"
              class="flex items-center gap-1.5 wb-hint text-wb-accent"
            >
              <CheckCircle2 class="w-4 h-4" />
              <span>Deck is legal for {{ draft.variant }} play.</span>
            </div>
            <div
              v-for="(err, idx) in liveValidation.errors"
              :key="idx"
              class="flex items-start gap-1.5 wb-hint text-wb-danger"
            >
              <AlertCircle class="w-4 h-4 shrink-0 mt-0.5" />
              <span>{{ err }}</span>
            </div>
          </div>
        </UiCard>
      </div>
    </div>

    <UiSaveBar
      v-if="!locked"
      :dirty="isDirty"
      :count="changedCount"
      :saving="isSaving"
      @save="save"
      @discard="reset"
    />

    <CardDesignerModal
      v-model:open="cardEditor.open.value"
      :item="cardEditor.item.value"
      :copyable="!locked"
      :style-options="styleOptions"
      @saved="onCardEdited"
      @copy="cardEditor.editCopy"
    />
    <DeckDeleteModal v-model:open="deleteOpen" :deck="deck" @deleted="emit('deleted', $event)" />
  </div>
</template>
