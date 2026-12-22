<script setup lang="ts">
import PageHeader from '@/components/workbench/PageHeader.vue'
import LibrarySourceCards from '@/components/admin/LibrarySourceCards.vue'
import ContentRatingPolicyCard from '@/components/admin/ContentRatingPolicyCard.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import { useSourceSettings } from '@/composables/useSourceSettings'
import {
  cardLibrarySettingsService,
  librarySettingsService,
  type LibrarySettings,
  type LibrarySettingsResponse,
  type SourceSettings,
  type WithBuiltin,
} from '@/services/librarySettingsService'

function editable(value: WithBuiltin<SourceSettings>): SourceSettings {
  return {
    builtin_enabled: value.builtin_enabled,
    default_source_id: value.default_source_id,
    sources: value.sources.map(({ id, name, url }) => ({ id, name, url })),
  }
}

function editablePolicy(value: LibrarySettingsResponse): LibrarySettings {
  return {
    builtin_enabled: value.builtin_enabled,
    default_source_id: value.default_source_id,
    sources: value.sources.map(({ id, name, url }) => ({ id, name, url })),
    max_age_rating: value.max_age_rating ?? 12,
    allow_unrated: value.allow_unrated ?? false,
    enforce_age_rating_everywhere: value.enforce_age_rating_everywhere ?? false,
  }
}

const { settings, builtin, isLoading, loadError, isDirty, changedCount, isSaving, reset, save } =
  useSourceSettings(cardLibrarySettingsService, editable, 'Card sources saved.')

const policy = useSourceSettings(librarySettingsService, editablePolicy, 'Content rating policy saved.')

async function saveAll(): Promise<void> {
  if (isDirty.value) await save()
  if (policy.isDirty.value) await policy.save()
}

function resetAll(): void {
  reset()
  policy.reset()
}
</script>

<template>
  <div class="space-y-6">
    <PageHeader
      title="Card sources"
      description="Where players browse TaleClash cards and decks, and the server-wide age rating policy."
    />

    <p v-if="loadError" class="wb-body text-wb-danger-text" role="alert">{{ loadError }}</p>
    <div v-else-if="isLoading || !settings || !builtin" class="flex justify-center py-10">
      <UiSpinner label="Loading card sources" />
    </div>

    <LibrarySourceCards
      v-else
      v-model="settings"
      :builtin="builtin"
      content="cards"
      :test="cardLibrarySettingsService.test"
    >
      <ContentRatingPolicyCard v-if="policy.settings.value" v-model="policy.settings.value" />
    </LibrarySourceCards>

    <UiSaveBar
      :dirty="isDirty || policy.isDirty.value"
      :count="changedCount + policy.changedCount.value"
      :saving="isSaving || policy.isSaving.value"
      @save="saveAll"
      @discard="resetAll"
    />
  </div>
</template>
