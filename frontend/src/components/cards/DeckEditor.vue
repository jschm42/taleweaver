<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { AlertCircle, CheckCircle2, Dices, Download, Minus, Plus, Trash2 } from 'lucide-vue-next'
import type {
  CardCatalogItem,
  DeckValidationResult,
  DieDefinition,
  RulesVariant,
  UserDeckRecord,
} from '@/types/cards'
import { cardsService } from '@/services/cardsService'
import { cloneValue, useDraft } from '@/composables/useDraft'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { coverChoice, validCoverChoice } from '@/utils/deckCover'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'
import CardTile from '@/components/cards/CardTile.vue'
import DeckArtPanel from '@/components/cards/DeckArtPanel.vue'
import DeckCoverPanel from '@/components/cards/DeckCoverPanel.vue'
import DeckCurveCharts from '@/components/cards/DeckCurveCharts.vue'

const props = defineProps<{
  deck: UserDeckRecord
  cards: CardCatalogItem[]
  dicePresets: DieDefinition[]
  styleOptions: string[]
}>()

const emit = defineEmits<{
  (e: 'saved', deck: UserDeckRecord): void
  (e: 'deleted', deckId: string): void
  (e: 'cardsUpdated'): void
  (e: 'export'): void
}>()

const confirm = useConfirm()
const toast = useToast()

const { draft, isDirty, changedCount, isSaving, reset, commit } = useDraft(() => ({
  name: props.deck.name,
  description: props.deck.description,
  variant: props.deck.variant,
  image_style: props.deck.image_style || null,
  cards: cloneValue(props.deck.cards),
  dice_bag: cloneValue(props.deck.dice_bag),
  cover: coverChoice(props.deck.cover),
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
  () => [draft.value.variant, draft.value.cards, draft.value.dice_bag],
  scheduleValidation,
  { deep: true },
)

function copyCount(cardId: string): number {
  return draft.value.cards.find((e) => e.card_id === cardId)?.count || 0
}

function addCard(cardId: string): void {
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

function addDie(preset: DieDefinition): void {
  if (draft.value.dice_bag.length >= 5) {
    toast.info('A dice bag holds at most 5 dice.')
    return
  }
  draft.value.dice_bag.push({
    ...cloneValue(preset),
    id: `${preset.id}_${draft.value.dice_bag.length + 1}`,
  })
}

function removeDie(idx: number): void {
  if (draft.value.dice_bag.length <= 3) {
    toast.info('A dice bag needs at least 3 dice.')
    return
  }
  draft.value.dice_bag.splice(idx, 1)
}

async function save(): Promise<void> {
  if (!draft.value.name.trim()) {
    toast.error('Enter a deck name.')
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

async function remove(): Promise<void> {
  const ok = await confirm({
    title: 'Delete deck',
    message: `Delete "${props.deck.name}"? Characters using it as their favourite deck will be cleared.`,
    confirmLabel: 'Delete',
    danger: true,
  })
  if (!ok) return
  try {
    await cardsService.deleteDeck(props.deck.id)
    toast.success('Deck deleted.')
    emit('deleted', props.deck.id)
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to delete deck.')
  }
}
</script>

<template>
  <div class="space-y-6">
    <UiCard :title="draft.name || 'Untitled deck'">
      <template #actions>
        <div class="flex items-center gap-2">
          <UiBadge :tone="liveValidation.valid ? 'accent' : 'warn'">
            {{ liveValidation.total_cards }} / {{ liveValidation.expected_cards }} cards
          </UiBadge>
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
          <UiButton variant="ghost" size="sm" :icon="Trash2" @click="remove">Delete</UiButton>
        </div>
      </template>

      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <UiField label="Deck name">
          <UiInput v-model="draft.name" placeholder="e.g. Ember Aggro" />
        </UiField>
        <UiField label="Rules variant">
          <UiSelect v-model="draft.variant" :options="VARIANT_OPTIONS" />
        </UiField>
        <UiField label="Description" class="md:col-span-2">
          <UiTextarea v-model="draft.description" :rows="2" placeholder="Optional notes about the deck strategy." />
        </UiField>
      </div>
    </UiCard>

    <DeckCoverPanel
      v-model:cover="draft.cover"
      :saved="deck.cover"
      :name="draft.name"
      :description="draft.description"
      :cards="draft.cards"
      :catalog="cards"
      :image-style="draft.image_style"
    />

    <DeckArtPanel
      v-model:image-style="draft.image_style"
      :deck-id="deck.id"
      :cards="draft.cards"
      :catalog="cards"
      :style-options="styleOptions"
      @cards-updated="emit('cardsUpdated')"
    />

    <DeckCurveCharts :validation="liveValidation" />

    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      <UiCard title="Card pool" class="lg:col-span-7">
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

      <div class="lg:col-span-5 space-y-4">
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
            <div
              v-for="entry in deckEntries"
              :key="entry.card_id"
              class="flex items-center justify-between gap-2 rounded-md border border-wb-line bg-wb-surface px-2.5 py-1.5"
            >
              <div class="flex items-center gap-2.5 min-w-0">
                <img
                  v-if="entry.item?.definition.image_url"
                  :src="entry.item.definition.image_url"
                  :alt="entry.item.definition.name"
                  class="w-8 h-11 rounded-md object-cover border border-wb-line shrink-0"
                />
                <div class="min-w-0">
                  <div class="wb-label text-wb-text truncate">
                    {{ entry.item?.definition.name || entry.card_id }}
                  </div>
                  <div class="wb-hint text-wb-muted">
                    {{ entry.item?.definition.cost ?? '?' }} Ember &middot;
                    {{ entry.item?.definition.kind.toLowerCase() || 'card' }}
                  </div>
                </div>
              </div>
              <div class="flex items-center gap-1 shrink-0">
                <UiIconButton :icon="Minus" label="Remove copy" size="sm" @click="removeCard(entry.card_id)" />
                <span class="wb-label text-wb-text w-5 text-center">{{ entry.count }}</span>
                <UiIconButton :icon="Plus" label="Add copy" size="sm" @click="addCard(entry.card_id)" />
              </div>
            </div>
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

        <UiCard title="Dice bag">
          <template #actions>
            <UiBadge tone="info">{{ draft.dice_bag.length }} / 5</UiBadge>
          </template>
          <div class="space-y-3">
            <div class="space-y-1.5">
              <div
                v-for="(die, idx) in draft.dice_bag"
                :key="`${die.id}-${idx}`"
                class="flex items-center justify-between rounded-md border border-wb-line bg-wb-canvas px-2.5 py-1.5"
              >
                <div class="flex items-center gap-2 min-w-0">
                  <Dices class="w-4 h-4 text-wb-info shrink-0" />
                  <div class="min-w-0">
                    <div class="wb-label text-wb-text truncate">{{ die.name }}</div>
                    <div class="wb-hint text-wb-muted wb-mono truncate">
                      [{{ die.faces.join(', ') }}]
                    </div>
                  </div>
                </div>
                <UiIconButton :icon="Minus" label="Remove die" size="sm" @click="removeDie(idx)" />
              </div>
            </div>
            <div class="flex flex-wrap gap-1.5">
              <UiButton
                v-for="preset in dicePresets"
                :key="preset.id"
                variant="secondary"
                size="sm"
                :icon="Plus"
                @click="addDie(preset)"
              >
                {{ preset.name }}
              </UiButton>
            </div>
          </div>
        </UiCard>
      </div>
    </div>

    <UiSaveBar
      :dirty="isDirty"
      :count="changedCount"
      :saving="isSaving"
      @save="save"
      @discard="reset"
    />
  </div>
</template>
