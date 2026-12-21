<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import type { CardCatalogItem, CardDefinition, CardWritePayload } from '@/types/cards'
import { authState } from '@/store/auth'
import { cardsService } from '@/services/cardsService'
import { useCardArtDrafts } from '@/composables/useCardArtDrafts'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import {
  cardToForm,
  draftFields,
  emptyCardForm,
  formToPayload,
  type CardFormState,
} from '@/utils/cardDesignerForm'
import { renderCardRulesText } from '@/utils/cardRulesClient'
import { isLicenseUrl } from '@/utils/licensePresets'
import CardAbilitiesEditor from '@/components/cards/CardAbilitiesEditor.vue'
import CardAiGeneratorPanel from '@/components/cards/CardAiGeneratorPanel.vue'
import CardArtworkTab from '@/components/cards/designer/CardArtworkTab.vue'
import CardBasicsTab from '@/components/cards/designer/CardBasicsTab.vue'
import CardCreditsTab from '@/components/cards/designer/CardCreditsTab.vue'
import CardPreviewPanel from '@/components/cards/designer/CardPreviewPanel.vue'
import OriginalCardNotice from '@/components/cards/designer/OriginalCardNotice.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiTabs from '@/components/ui/UiTabs.vue'

type DesignerTab = 'basics' | 'abilities' | 'artwork' | 'credits' | 'ai'

const open = defineModel<boolean>('open', { default: false })

const props = withDefaults(
  defineProps<{
    item?: CardCatalogItem | null
    styleOptions?: string[]
    /** Offers a copy for originals. */
    copyable?: boolean
  }>(),
  { item: null, styleOptions: () => [], copyable: true },
)

const emit = defineEmits<{ saved: [item: CardCatalogItem]; copy: [item: CardCatalogItem] }>()

const toast = useToast()
const confirm = useConfirm()
const art = useCardArtDrafts()

const form = reactive<CardFormState>(emptyCardForm())
const baseline = ref('')
const tab = ref<DesignerTab>('basics')
const aiBusy = ref(false)
const saving = ref(false)
const nameError = ref<string | null>(null)

const isEdit = computed(() => Boolean(props.item))
/** Core and installed cards are originals: here they only take a personal picture. */
const locked = computed(() => Boolean(props.item?.locked))
const busy = computed(() => saving.value || aiBusy.value || art.drawing.value)
const dirty = computed(() => art.drafts.value.length > 0 || JSON.stringify(form) !== baseline.value)
const usedInDecks = computed(() => props.item?.used_in_decks.length ?? 0)

const tabs = computed<{ id: DesignerTab; label: string; count?: number }[]>(() => [
  { id: 'basics', label: 'Basics' },
  { id: 'abilities', label: 'Abilities', count: form.keywords.length + form.abilities.length },
  { id: 'artwork', label: 'Artwork', count: art.drafts.value.length },
  { id: 'credits', label: 'Credits' },
  { id: 'ai', label: 'AI draft' },
])

const dialogTitle = computed(() => {
  if (locked.value) return 'Change picture'
  return isEdit.value ? 'Edit card' : 'Design custom card'
})

const previewCard = computed<CardDefinition>(() => {
  const payload = formToPayload(form)
  return {
    ...payload,
    id: payload.id || 'PREVIEW',
    set_id: payload.set_id || 'OWN',
    name: payload.name || 'Untitled Card',
    rules_text: renderCardRulesText({ ...payload, duration: payload.duration ?? null }),
    origin: form.origin,
    image_url: art.currentUrl.value,
  }
})

watch(
  [open, () => props.item],
  ([isOpen]) => {
    if (!isOpen) return
    const credits = { author: authState.user?.username, ...authState.user?.content_credits }
    Object.assign(form, props.item ? cardToForm(props.item.definition) : emptyCardForm(credits))
    baseline.value = JSON.stringify(form)
    art.reset(props.item?.definition.image_url || null)
    tab.value = locked.value ? 'artwork' : 'basics'
    nameError.value = null
  },
  { immediate: true },
)

/** Closes the dialog, asking first when changes would be lost; false when it stays open. */
async function requestClose(): Promise<boolean> {
  if (busy.value) return false
  if (dirty.value) {
    const ok = await confirm({
      title: 'Discard changes?',
      message: 'Your changes and generated images have not been saved.',
      confirmLabel: 'Discard',
      danger: true,
    })
    if (!ok) return false
  }
  art.reset(null)
  open.value = false
  return true
}

async function copyInstead(): Promise<void> {
  const item = props.item
  if (item && (await requestClose())) emit('copy', item)
}

async function applyAiDraft(draft: CardDefinition): Promise<void> {
  if (form.name.trim() || form.abilities.length > 0) {
    const ok = await confirm({
      title: `Use the draft "${draft.name}"?`,
      message: 'It replaces name, values, abilities, flavor text and image prompt of this card.',
      confirmLabel: 'Use draft',
    })
    if (!ok) return
  }
  Object.assign(form, draftFields(draft))
  nameError.value = null
  tab.value = 'basics'
}

function validate(): boolean {
  nameError.value = form.name.trim() ? null : 'Card name is required.'
  if (nameError.value) {
    tab.value = 'basics'
    return false
  }
  if (!isLicenseUrl(form.license_url)) {
    tab.value = 'credits'
    return false
  }
  return true
}

function store(payload: CardWritePayload): Promise<CardCatalogItem> {
  if (!props.item) return cardsService.createCard(payload)
  if (!locked.value) return cardsService.updateCard(props.item.id, payload)
  const { image_prompt, image_style, art_draft_url } = payload
  return cardsService.setPersonalArtwork(props.item.id, { image_prompt, image_style, art_draft_url })
}

async function save(): Promise<void> {
  if (busy.value || !validate()) return
  saving.value = true
  try {
    const payload = { ...formToPayload(form), art_draft_url: art.selected.value }
    const saved = await store(payload)
    art.settle(saved.definition.image_url || null)
    toast.success(isEdit.value ? 'Card updated.' : 'Custom card created.')
    emit('saved', saved)
    open.value = false
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to save card.')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <UiModal
    :open="open"
    :title="dialogTitle"
    size="xl"
    :persistent="busy"
    @update:open="requestClose"
  >
    <div class="grid grid-cols-1 md:grid-cols-[240px_1fr] gap-6">
      <CardPreviewPanel :card="previewCard" class="self-start md:sticky md:top-0" />

      <div class="min-w-0 space-y-5 md:min-h-[39rem]">
        <OriginalCardNotice v-if="item && locked" :item="item" :copyable="copyable" :disabled="busy" @copy="copyInstead" />
        <UiTabs v-if="!locked" v-model="tab" :tabs="tabs" label="Card sections" />
        <CardBasicsTab
          v-if="tab === 'basics'"
          :form="form"
          :name-error="nameError"
          :disabled="busy"
          role="tabpanel"
          aria-label="Basics"
        />
        <CardAbilitiesEditor
          v-if="tab === 'abilities'"
          v-model:keywords="form.keywords"
          v-model:abilities="form.abilities"
          :kind="form.kind"
          :disabled="busy"
          role="tabpanel"
          aria-label="Abilities"
        />
        <CardCreditsTab
          v-if="tab === 'credits'"
          :form="form"
          :is-edit="isEdit"
          :released-version="item?.released_version ?? null"
          :disabled="busy"
          role="tabpanel"
          aria-label="Credits"
        />
        <!-- These two keep their input and running requests while another tab is open. -->
        <CardArtworkTab
          v-show="tab === 'artwork'"
          :form="form"
          :art="art"
          :style-options="styleOptions"
          :disabled="busy"
          role="tabpanel"
          aria-label="Artwork"
          @busy="aiBusy = $event"
        />
        <CardAiGeneratorPanel
          v-show="tab === 'ai'"
          :name="form.name"
          role="tabpanel"
          @generated="applyAiDraft"
          @busy="aiBusy = $event"
        />
      </div>
    </div>

    <template #footer>
      <span v-if="usedInDecks > 0" class="wb-hint mr-auto">
        Used in {{ usedInDecks }} deck{{ usedInDecks === 1 ? '' : 's' }} (changes apply there).
      </span>
      <UiButton variant="ghost" :disabled="busy" @click="requestClose">Cancel</UiButton>
      <UiButton variant="primary" :loading="saving" :disabled="busy" @click="save">
        {{ isEdit ? 'Save changes' : 'Create card' }}
      </UiButton>
    </template>
  </UiModal>
</template>
