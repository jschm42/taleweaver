<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Download } from 'lucide-vue-next'
import type { CardCatalogItem, UserDeckRecord } from '@/types/cards'
import type { PackageMeta } from '@/types/cardPackages'
import { cardPackageService, ChangedSinceReleaseError } from '@/services/cardPackageService'
import { authState } from '@/store/auth'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { restrictedCards } from '@/utils/cardPackages'
import { AGE_RATING_OPTIONS } from '@/utils/contentRating'
import { isLicenseUrl } from '@/utils/licensePresets'
import CreditsFields from '@/components/cards/CreditsFields.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'

/** Exports a deck as `.deckz`, or the chosen own cards as one `.cardz`. */
const open = defineModel<boolean>('open', { required: true })

const props = withDefaults(
  defineProps<{
    /** Cards to choose from, or the cards of `deck`. */
    cards: CardCatalogItem[]
    deck?: UserDeckRecord | null
  }>(),
  { deck: null },
)

const emit = defineEmits<{ exported: [] }>()

const confirm = useConfirm()
const toast = useToast()
const meta = ref<PackageMeta>(startMeta())
const selected = ref<string[]>([])
const exporting = ref(false)

const ownCards = computed(() => props.cards.filter((item) => !item.readonly))
const chosen = computed(() => ownCards.value.filter((item) => props.deck || selected.value.includes(item.id)))
const suffix = computed(() => (props.deck ? '.deckz' : '.cardz'))
const restricted = computed(() =>
  restrictedCards(chosen.value, [authState.user?.username || '', meta.value.author]),
)
const blocked = computed(() => {
  if (!isLicenseUrl(meta.value.license_url) || !meta.value.release.trim()) return true
  return !props.deck && (chosen.value.length === 0 || !meta.value.title.trim())
})

function startMeta(): PackageMeta {
  const single = !props.deck && props.cards.length === 1 ? props.cards[0].definition : null
  const credits = props.deck?.credits ?? single ?? {
    author: authState.user?.username,
    ...authState.user?.content_credits,
  }
  return {
    title: props.deck?.name ?? single?.name ?? '',
    description: '',
    age_rating: null,
    release: props.deck?.release ?? single?.version ?? '1.0.0',
    author: credits.author || '',
    copyright: credits.copyright || '',
    license: credits.license || '',
    license_url: credits.license_url || '',
  }
}

watch(
  open,
  (isOpen) => {
    if (!isOpen) return
    meta.value = startMeta()
    selected.value = ownCards.value.map((item) => item.id)
  },
  { immediate: true },
)

function toggle(id: string, checked: boolean): void {
  selected.value = checked ? [...selected.value, id] : selected.value.filter((item) => item !== id)
}

function send(raiseVersions: boolean): Promise<void> {
  if (props.deck) return cardPackageService.exportDeck(props.deck.id, meta.value, raiseVersions)
  return cardPackageService.exportCards(chosen.value.map((item) => item.id), meta.value, raiseVersions)
}

/** An exported version stays as it is, so changed works go out with a new one. */
async function sendWithNewVersions(): Promise<boolean> {
  try {
    await send(false)
    return true
  } catch (err: unknown) {
    if (!(err instanceof ChangedSinceReleaseError)) throw err
    const ok = await confirm({
      title: 'Raise the versions?',
      message: `Changed since the last export: ${err.names.join(', ')}. They need a higher version, so that nobody mistakes them for the exported ones.`,
      confirmLabel: 'Raise and export',
    })
    if (ok) await send(true)
    return ok
  }
}

async function run(): Promise<void> {
  exporting.value = true
  try {
    if (!(await sendWithNewVersions())) return
    toast.success('Export finished.')
    emit('exported')
    open.value = false
  } catch (err: unknown) {
    toast.error(err instanceof Error && err.message ? err.message : 'Export failed.')
  } finally {
    exporting.value = false
  }
}
</script>

<template>
  <UiModal
    v-model:open="open"
    :title="deck ? 'Export deck' : 'Export cards'"
    :description="deck
      ? 'One file with the deck, its cover, your cards and your pictures of core cards. The core cards themselves are on every server already.'
      : 'One file with the chosen cards and their artwork. Base set cards are on every server already.'"
    size="lg"
    :persistent="exporting"
  >
    <div class="space-y-5">
      <div v-if="!deck" class="space-y-2">
        <div class="flex items-center justify-between gap-3">
          <span class="wb-label">Cards ({{ chosen.length }} of {{ ownCards.length }})</span>
          <span class="flex gap-1">
            <UiButton size="sm" variant="ghost" @click="selected = ownCards.map((item) => item.id)">All</UiButton>
            <UiButton size="sm" variant="ghost" @click="selected = []">None</UiButton>
          </span>
        </div>
        <div class="grid max-h-48 grid-cols-1 gap-1.5 overflow-y-auto rounded-md border border-wb-line p-3 sm:grid-cols-2">
          <UiCheckbox
            v-for="item in ownCards"
            :key="item.id"
            :model-value="selected.includes(item.id)"
            :label="item.definition.name"
            :disabled="exporting"
            @update:model-value="toggle(item.id, Boolean($event))"
          />
        </div>
      </div>

      <template v-if="!deck">
        <UiField label="Title">
          <UiInput v-model="meta.title" maxlength="120" :disabled="exporting" placeholder="e.g. Harbor Town" />
        </UiField>
        <UiField label="Description">
          <UiTextarea v-model="meta.description" :rows="2" :maxlength="500" :disabled="exporting" />
        </UiField>
      </template>

      <CreditsFields v-model="meta" :disabled="exporting">
        <UiField label="Version" hint="Raise it when you share a changed version.">
          <UiInput v-model="meta.release" maxlength="32" :disabled="exporting" placeholder="1.0.0" />
        </UiField>
      </CreditsFields>
      <UiField label="Age rating" hint="Online libraries hide packages without a rating by default.">
        <UiSelect
          v-model="meta.age_rating"
          :options="AGE_RATING_OPTIONS"
          :disabled="exporting"
          placeholder="Not rated"
        />
      </UiField>
      <p class="wb-hint">These credits describe the {{ deck ? 'deck' : 'package' }}. Each card keeps its own.</p>

      <UiNotice v-if="restricted.length > 0" tone="warn">
        Made by others without permission to share:
        {{ restricted.map((item) => item.definition.name).join(', ') }}.
        Ask the author before you pass the file on.
      </UiNotice>
    </div>

    <template #footer>
      <UiButton variant="ghost" :disabled="exporting" @click="open = false">Cancel</UiButton>
      <UiButton variant="primary" :icon="Download" :loading="exporting" :disabled="blocked" @click="run">
        Export {{ suffix }}
      </UiButton>
    </template>
  </UiModal>
</template>
