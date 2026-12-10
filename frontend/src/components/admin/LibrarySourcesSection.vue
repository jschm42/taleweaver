<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Plus, Trash2 } from 'lucide-vue-next'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiSelect, { type SelectOption } from '@/components/ui/UiSelect.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import { useDraft } from '@/composables/useDraft'
import { useToast } from '@/composables/useToast'
import {
  librarySettingsService,
  type LibrarySettings,
  type LibrarySettingsResponse,
} from '@/services/librarySettingsService'
import { AGE_RATING_OPTIONS } from '@/utils/contentRating'

const MAX_SERVER_SOURCES = 20

const toast = useToast()
const response = ref<LibrarySettingsResponse | null>(null)
const loadError = ref('')
const isLoading = ref(true)

const saved = computed<LibrarySettings | null>(() => {
  const value = response.value
  if (!value) {
    return null
  }
  return {
    builtin_enabled: value.builtin_enabled,
    default_source_id: value.default_source_id,
    sources: value.sources.map(({ id, name, url }) => ({ id, name, url })),
    max_age_rating: value.max_age_rating ?? 12,
    allow_unrated: value.allow_unrated ?? false,
  }
})

const { draft: settings, isDirty, changedCount, isSaving, reset, commit } = useDraft(() => saved.value)

/** Sources that can be the default: the built-in one (when on) and every named server source. */
const defaultOptions = computed<SelectOption[]>(() => {
  const draft = settings.value
  if (!draft || !response.value) {
    return []
  }
  const options: SelectOption[] = draft.builtin_enabled
    ? [{ value: 'official', label: response.value.builtin.name }]
    : []
  for (const source of draft.sources) {
    if (source.id && source.name.trim()) {
      options.push({ value: `server:${source.id}`, label: source.name })
    }
  }
  return options
})

const defaultError = computed(() => {
  const draft = settings.value
  if (!draft || defaultOptions.value.length === 0) {
    return null
  }
  const valid = defaultOptions.value.some((option) => option.value === draft.default_source_id)
  return valid ? null : 'Pick one of the available sources.'
})

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err)
}

/** New sources get their id on the client so they can be picked as default before saving. */
function newSourceId(): string {
  return Math.random().toString(36).slice(2, 10).padEnd(8, '0')
}

function addSource(): void {
  const draft = settings.value
  if (draft && draft.sources.length < MAX_SERVER_SOURCES) {
    draft.sources.push({ id: newSourceId(), name: '', url: '' })
  }
}

function removeSource(index: number): void {
  settings.value?.sources.splice(index, 1)
}

async function load(): Promise<void> {
  isLoading.value = true
  loadError.value = ''
  try {
    response.value = await librarySettingsService.load()
  } catch (err) {
    loadError.value = errorMessage(err)
  } finally {
    isLoading.value = false
  }
}

async function save(): Promise<void> {
  if (defaultError.value) {
    toast.error(defaultError.value)
    return
  }
  try {
    let updated: LibrarySettingsResponse | null = null
    await commit(async (draft) => {
      if (draft) {
        updated = await librarySettingsService.save(draft)
      }
    })
    if (updated) {
      response.value = updated
    }
    toast.success('Adventure sources saved.')
  } catch (err) {
    toast.error(errorMessage(err))
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="space-y-6">
    <PageHeader
      title="Adventure sources"
      description="Where players browse adventures to download. Sources set here are shared and cannot be changed by players."
    />

    <p v-if="loadError" class="wb-body text-wb-danger-text" role="alert">{{ loadError }}</p>
    <div v-else-if="isLoading || !settings || !response" class="flex justify-center py-10">
      <UiSpinner label="Loading adventure sources" />
    </div>

    <template v-else>
      <UiCard title="Defaults">
        <div class="space-y-5">
          <UiToggle
            v-model="settings.builtin_enabled"
            :label="`Offer ${response.builtin.name}`"
            :description="response.builtin.url"
          />
          <UiField
            label="Default source"
            hint="Opened first in the adventure library; players can switch to any other source."
            :error="defaultError"
          >
            <template #default="{ id }">
              <UiSelect
                :id="id"
                v-model="settings.default_source_id"
                :options="defaultOptions"
                :disabled="defaultOptions.length === 0"
                placeholder="No source available"
              />
            </template>
          </UiField>
        </div>
      </UiCard>

      <UiCard
        title="Content rating policy"
        description="Controls which adventures appear in the Adventure Library and which files may be imported."
      >
        <div class="space-y-5">
          <UiField
            label="Maximum allowed age rating"
            hint="Adventures rated above this limit are hidden in the Adventure Library and rejected on import."
          >
            <template #default="{ id }">
              <UiSelect
                :id="id"
                v-model="settings.max_age_rating"
                :options="AGE_RATING_OPTIONS"
              />
            </template>
          </UiField>
          <UiToggle
            v-model="settings.allow_unrated"
            label="Allow unrated adventures"
            description="Allow browsing and importing legacy adventures that have no age rating."
          />
        </div>
      </UiCard>

      <UiCard title="Server sources" description="Any https server that publishes adventures in the TaleWeaver library format.">
        <UiEmptyState
          v-if="settings.sources.length === 0"
          title="No server sources"
          description="Add a source to share another adventure collection with all players."
        />
        <div v-else class="space-y-3">
          <div
            v-for="(source, index) in settings.sources"
            :key="source.id ?? index"
            class="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_2fr_auto] sm:items-end"
          >
            <UiField :label="`Name ${index + 1}`">
              <template #default="{ id }">
                <UiInput :id="id" v-model="source.name" placeholder="Community adventures" />
              </template>
            </UiField>
            <UiField label="URL">
              <template #default="{ id }">
                <UiInput :id="id" v-model="source.url" type="url" mono placeholder="https://adventures.example.org/library" />
              </template>
            </UiField>
            <UiIconButton :icon="Trash2" label="Remove source" variant="danger" @click="removeSource(index)" />
          </div>
        </div>
        <div class="mt-4">
          <UiButton
            variant="secondary"
            size="sm"
            :icon="Plus"
            :disabled="settings.sources.length >= MAX_SERVER_SOURCES"
            @click="addSource"
          >
            Add source
          </UiButton>
        </div>
      </UiCard>
    </template>

    <UiSaveBar :dirty="isDirty" :count="changedCount" :saving="isSaving" @save="save" @discard="reset" />
  </div>
</template>
