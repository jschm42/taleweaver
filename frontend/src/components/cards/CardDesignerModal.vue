<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { Sparkles } from 'lucide-vue-next'
import type {
  AbilityBlock,
  CardCatalogItem,
  CardDefinition,
  CardKind,
  CardRarity,
  CardWritePayload,
  DeckArtQuality,
} from '@/types/cards'
import { authState } from '@/store/auth'
import { cardsService } from '@/services/cardsService'
import { useToast } from '@/composables/useToast'
import {
  CARD_KIND_OPTIONS,
  CARD_RARITY_OPTIONS,
  evaluateCardBudget,
  renderCardRulesText,
} from '@/utils/cardRulesClient'
import CardAbilitiesEditor from '@/components/cards/CardAbilitiesEditor.vue'
import CardAiGeneratorPanel from '@/components/cards/CardAiGeneratorPanel.vue'
import CardTile from '@/components/cards/CardTile.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDisclosure from '@/components/ui/UiDisclosure.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInfoPopover from '@/components/ui/UiInfoPopover.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiSection from '@/components/ui/UiSection.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'

const open = defineModel<boolean>('open', { default: false })

const props = withDefaults(
  defineProps<{
    item?: CardCatalogItem | null
    styleOptions?: string[]
  }>(),
  {
    item: null,
    styleOptions: () => [],
  },
)

const emit = defineEmits<{
  saved: [item: CardCatalogItem]
  close: []
}>()

const toast = useToast()

const QUALITY_OPTIONS: { value: DeckArtQuality; label: string }[] = [
  { value: 'simple', label: 'Simple' },
  { value: 'advanced', label: 'Advanced' },
]

interface CardFormState {
  id: string
  set_id: string
  name: string
  kind: CardKind
  cost: number
  might: number
  endurance: number
  duration: number | null
  keywords: string[]
  abilities: AbilityBlock[]
  flavor: string
  rarity: CardRarity
  author: string
  copyright: string
  version: string
  image_style: string
  image_prompt: string
  image_url: string | null
  origin: string
}

const form = reactive<CardFormState>({
  id: '',
  set_id: 'OWN',
  name: '',
  kind: 'FIGHTER',
  cost: 2,
  might: 2,
  endurance: 3,
  duration: null,
  keywords: [],
  abilities: [],
  flavor: '',
  rarity: 'COMMON',
  author: '',
  copyright: '',
  version: '1.0',
  image_style: '',
  image_prompt: '',
  image_url: null,
  origin: 'own',
})

const persistedId = ref<string | null>(null)
const aiOpen = ref(true)
const aiBusy = ref(false)
const saving = ref(false)
const generatingArt = ref(false)
const artQuality = ref<DeckArtQuality>('simple')
const nameError = ref<string | null>(null)

const isEdit = computed(() => Boolean(persistedId.value))
const locked = computed(() => saving.value || generatingArt.value || aiBusy.value)
const usedInDecksCount = computed(() => props.item?.used_in_decks.length ?? 0)

const selectStyleOptions = computed(() => [
  { value: '', label: 'Default / no style' },
  ...props.styleOptions.map((style) => ({ value: style, label: style })),
])

const liveRulesText = computed(() =>
  renderCardRulesText({
    kind: form.kind,
    duration: form.kind === 'SEAL' ? form.duration : null,
    keywords: form.keywords,
    abilities: form.abilities,
  }),
)

const liveBudget = computed(() =>
  evaluateCardBudget({
    kind: form.kind,
    cost: Number(form.cost) || 0,
    might: form.kind === 'FIGHTER' ? Number(form.might) || 0 : 0,
    endurance: form.kind === 'FIGHTER' ? Number(form.endurance) || 0 : 0,
    duration: form.kind === 'SEAL' ? form.duration : null,
    keywords: form.keywords,
    abilities: form.abilities,
    rarity: form.rarity,
  }),
)

const previewCard = computed<CardDefinition>(() => ({
  id: persistedId.value || form.id.trim().toUpperCase() || 'PREVIEW',
  set_id: form.set_id.trim() || 'OWN',
  name: form.name.trim() || 'Untitled Card',
  kind: form.kind,
  cost: Math.max(0, Math.min(7, Number(form.cost) || 0)),
  might: form.kind === 'FIGHTER' ? Math.max(0, Math.min(20, Number(form.might) || 0)) : 0,
  endurance: form.kind === 'FIGHTER' ? Math.max(1, Math.min(30, Number(form.endurance) || 1)) : 0,
  duration: form.kind === 'SEAL' ? form.duration : null,
  keywords: form.keywords,
  abilities: form.abilities,
  rules_text: liveRulesText.value,
  flavor: form.flavor,
  rarity: form.rarity,
  origin: form.origin,
  author: form.author.trim() || null,
  copyright: form.copyright.trim() || null,
  version: form.version.trim() || '1.0',
  image_style: form.image_style || null,
  image_url: form.image_url,
  image_prompt: form.image_prompt.trim() || null,
}))

function resetFromItem(item: CardCatalogItem | null): void {
  nameError.value = null
  if (!item) {
    persistedId.value = null
    Object.assign(form, {
      id: '',
      set_id: 'OWN',
      name: '',
      kind: 'FIGHTER',
      cost: 2,
      might: 2,
      endurance: 3,
      duration: null,
      keywords: [],
      abilities: [],
      flavor: '',
      rarity: 'COMMON',
      author: authState.user?.username || '',
      copyright: '',
      version: '1.0',
      image_style: '',
      image_prompt: '',
      image_url: null,
      origin: 'own',
    })
    aiOpen.value = true
    return
  }

  const def = item.definition
  persistedId.value = def.id
  Object.assign(form, {
    id: def.id,
    set_id: def.set_id || 'OWN',
    name: def.name,
    kind: def.kind,
    cost: def.cost,
    might: def.might,
    endurance: def.kind === 'FIGHTER' ? Math.max(1, def.endurance) : 0,
    duration: def.duration ?? null,
    keywords: [...def.keywords],
    abilities: def.abilities.map((ab) => ({ ...ab })),
    flavor: def.flavor || '',
    rarity: def.rarity,
    author: def.author || '',
    copyright: def.copyright || '',
    version: def.version || '1.0',
    image_style: def.image_style || '',
    image_prompt: def.image_prompt || '',
    image_url: def.image_url || null,
    origin: def.origin || 'own',
  })
  aiOpen.value = false
}

watch(
  [open, () => props.item],
  ([isOpen]) => {
    if (isOpen) resetFromItem(props.item)
  },
  { immediate: true },
)

function applyAiDraft(draft: CardDefinition): void {
  form.name = draft.name
  form.kind = draft.kind
  form.cost = draft.cost
  form.might = draft.kind === 'FIGHTER' ? draft.might : 0
  form.endurance = draft.kind === 'FIGHTER' ? Math.max(1, draft.endurance) : 0
  form.duration = draft.kind === 'SEAL' ? (draft.duration ?? null) : null
  form.keywords = [...draft.keywords]
  form.abilities = draft.abilities.map((ab) => ({ ...ab }))
  form.flavor = draft.flavor || ''
  form.rarity = draft.rarity
  form.image_prompt = draft.image_prompt || ''
  nameError.value = null
}

function buildPayload(): CardWritePayload | null {
  const name = form.name.trim()
  if (!name) {
    nameError.value = 'Card name is required.'
    return null
  }
  nameError.value = null
  const isFighter = form.kind === 'FIGHTER'
  const rawDuration = form.kind === 'SEAL' ? form.duration : null
  return {
    id: isEdit.value ? undefined : form.id.trim().toUpperCase() || undefined,
    set_id: form.set_id.trim() || 'OWN',
    name,
    kind: form.kind,
    cost: Math.max(0, Math.min(7, Number(form.cost) || 0)),
    might: isFighter ? Math.max(0, Math.min(20, Number(form.might) || 0)) : 0,
    endurance: isFighter ? Math.max(1, Math.min(30, Number(form.endurance) || 1)) : 0,
    duration: rawDuration == null ? null : Math.max(1, Math.min(10, Number(rawDuration) || 1)),
    keywords: form.keywords,
    abilities: form.abilities,
    flavor: form.flavor.trim(),
    rarity: form.rarity,
    author: form.author.trim() || null,
    copyright: form.copyright.trim() || null,
    version: form.version.trim() || '1.0',
    image_style: form.image_style.trim() || null,
    image_prompt: form.image_prompt.trim() || null,
  }
}

async function persistCard(closeAfter: boolean): Promise<CardCatalogItem | null> {
  const payload = buildPayload()
  if (!payload) return null
  saving.value = true
  try {
    const saved = persistedId.value
      ? await cardsService.updateCard(persistedId.value, payload)
      : await cardsService.createCard(payload)
    persistedId.value = saved.id
    form.id = saved.id
    form.image_url = saved.definition.image_url || null
    form.origin = saved.definition.origin
    emit('saved', saved)
    if (closeAfter) {
      toast.success(isEdit.value ? 'Card updated.' : 'Custom card created.')
      open.value = false
    }
    return saved
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to save card.')
    return null
  } finally {
    saving.value = false
  }
}

async function generateArtwork(): Promise<void> {
  let targetId = persistedId.value
  if (!targetId) {
    const created = await persistCard(false)
    if (!created) return
    targetId = created.id
  }
  generatingArt.value = true
  try {
    const updated = await cardsService.generateCardImage(targetId, {
      image_style: form.image_style.trim() || null,
      quality: artQuality.value,
      image_prompt: form.image_prompt.trim() || null,
    })
    form.image_url = updated.definition.image_url || null
    emit('saved', updated)
    toast.success('Card artwork generated.')
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to generate artwork.')
  } finally {
    generatingArt.value = false
  }
}

function handleOptionalDuration(raw: string | number | null): void {
  if (raw === '' || raw === null) {
    form.duration = null
    return
  }
  form.duration = Math.max(1, Math.min(10, Math.trunc(Number(raw) || 1)))
}
</script>

<template>
  <UiModal
    v-model:open="open"
    :title="isEdit ? 'Edit card' : 'Design custom card'"
    description="Craft values, abilities, attribution, and artwork for a single Talewyrd card."
    size="xl"
    :persistent="saving || generatingArt"
    @close="emit('close')"
  >
    <div class="grid grid-cols-1 lg:grid-cols-[270px_1fr] gap-6">
      <!-- Left preview & artwork column -->
      <div class="space-y-4">
        <CardTile :card="previewCard" size="lg" :interactive="false" />

        <div class="rounded-xl border border-wb-line bg-wb-canvas p-3 space-y-2">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-1.5">
              <span class="wb-label">Point budget</span>
              <UiInfoPopover
                title="Card point budget"
                text="Budget = 3 + 3 × Ember cost (+1 for Legendary). Over-budget cards are still allowed for custom play, but flagged as strong."
              />
            </div>
            <UiBadge :tone="liveBudget.over_budget ? 'warn' : 'accent'">
              {{ liveBudget.used }} / {{ liveBudget.budget }}
            </UiBadge>
          </div>
          <div class="wb-hint text-wb-muted leading-snug">
            {{ liveRulesText || 'No keywords or abilities configured yet.' }}
          </div>
        </div>

        <div class="rounded-xl border border-wb-line bg-wb-canvas p-3 space-y-3">
          <div class="wb-label">Artwork</div>
          <UiField label="Style">
            <UiSelect v-model="form.image_style" :options="selectStyleOptions" size="sm" :disabled="locked" />
          </UiField>
          <UiSegmented v-model="artQuality" :options="QUALITY_OPTIONS" label="Artwork quality" />
          <UiField label="Image prompt" hint="English illustration-only description.">
            <UiTextarea
              v-model="form.image_prompt"
              :rows="3"
              :disabled="locked"
              placeholder="Vertical fantasy illustration of..."
            />
          </UiField>
          <UiButton
            variant="ai"
            size="sm"
            class="w-full"
            :icon="Sparkles"
            :loading="generatingArt"
            :disabled="locked"
            @click="generateArtwork"
          >
            {{ form.image_url ? 'Regenerate artwork' : 'Generate artwork' }}
          </UiButton>
        </div>
      </div>

      <!-- Right form column -->
      <div class="space-y-5 min-w-0">
        <UiDisclosure v-model:open="aiOpen" label="Generate with AI" hint="Draft stats, abilities & art prompt">
          <CardAiGeneratorPanel
            :name="form.name"
            @generated="applyAiDraft"
            @busy="aiBusy = $event"
          />
        </UiDisclosure>

        <UiSection title="Card identity">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <UiField label="Name" required :error="nameError">
              <UiInput v-model="form.name" maxlength="80" :disabled="locked" placeholder="e.g. Harbor Lantern" />
            </UiField>
            <UiField label="Card ID" hint="Optional on create (auto-derived from name).">
              <UiInput
                v-model="form.id"
                mono
                maxlength="64"
                :disabled="locked || isEdit"
                placeholder="HARBOR_LANTERN"
              />
            </UiField>
            <UiField label="Set">
              <UiInput v-model="form.set_id" maxlength="80" :disabled="locked" placeholder="OWN" />
            </UiField>
            <UiField label="Kind">
              <UiSelect v-model="form.kind" :options="CARD_KIND_OPTIONS" :disabled="locked" />
            </UiField>
            <UiField label="Rarity">
              <UiSelect v-model="form.rarity" :options="CARD_RARITY_OPTIONS" :disabled="locked" />
            </UiField>
          </div>
        </UiSection>

        <UiSection title="Cost & stats">
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <UiField label="Ember cost (0-7)">
              <UiInput v-model.number="form.cost" type="number" min="0" max="7" :disabled="locked" />
            </UiField>
            <UiField v-if="form.kind === 'FIGHTER'" label="Might (0-20)">
              <UiInput v-model.number="form.might" type="number" min="0" max="20" :disabled="locked" />
            </UiField>
            <UiField v-if="form.kind === 'FIGHTER'" label="Endurance (1-30)">
              <UiInput v-model.number="form.endurance" type="number" min="1" max="30" :disabled="locked" />
            </UiField>
            <UiField v-if="form.kind === 'SEAL'" label="Duration (turns)" hint="Empty = permanent">
              <UiInput
                :model-value="form.duration"
                type="number"
                min="1"
                max="10"
                placeholder="Permanent"
                :disabled="locked"
                @update:model-value="handleOptionalDuration"
              />
            </UiField>
          </div>
        </UiSection>

        <UiSection title="Keywords & abilities">
          <CardAbilitiesEditor
            v-model:keywords="form.keywords"
            v-model:abilities="form.abilities"
            :disabled="locked"
          />
        </UiSection>

        <UiSection title="Flavor & attribution">
          <div class="space-y-3">
            <UiField label="Flavor text" :count="form.flavor.length" :max-length="400">
              <UiTextarea
                v-model="form.flavor"
                :rows="2"
                maxlength="400"
                :disabled="locked"
                placeholder="One atmospheric sentence about this card..."
              />
            </UiField>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <UiField label="Author" :count="form.author.length" :max-length="120">
                <UiInput v-model="form.author" maxlength="120" :disabled="locked" placeholder="Creator name" />
              </UiField>
              <UiField label="Version" :count="form.version.length" :max-length="32">
                <UiInput v-model="form.version" maxlength="32" :disabled="locked" placeholder="1.0" />
              </UiField>
            </div>
            <UiField label="Copyright" :count="form.copyright.length" :max-length="200">
              <UiInput
                v-model="form.copyright"
                maxlength="200"
                :disabled="locked"
                placeholder="e.g. © 2026 Your Name or CC BY-SA 4.0"
              />
            </UiField>
          </div>
        </UiSection>
      </div>
    </div>

    <template #footer>
      <div class="flex flex-wrap items-center justify-between gap-3 w-full">
        <span class="wb-hint text-wb-muted">
          <template v-if="isEdit && usedInDecksCount > 0">
            Used in {{ usedInDecksCount }} deck{{ usedInDecksCount === 1 ? '' : 's' }} (changes apply there).
          </template>
        </span>
        <div class="flex items-center gap-2">
          <UiButton variant="ghost" :disabled="saving || generatingArt" @click="open = false">
            Cancel
          </UiButton>
          <UiButton :loading="saving" :disabled="locked" @click="persistCard(true)">
            {{ isEdit ? 'Save changes' : 'Create card' }}
          </UiButton>
        </div>
      </div>
    </template>
  </UiModal>
</template>
