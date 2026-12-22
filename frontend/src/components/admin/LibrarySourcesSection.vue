<script setup lang="ts">
import PageHeader from '@/components/workbench/PageHeader.vue'
import LibrarySourceCards from '@/components/admin/LibrarySourceCards.vue'
import ContentRatingPolicyCard from '@/components/admin/ContentRatingPolicyCard.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import { useSourceSettings } from '@/composables/useSourceSettings'
import {
  librarySettingsService,
  type LibrarySettings,
  type LibrarySettingsResponse,
} from '@/services/librarySettingsService'

function editable(value: LibrarySettingsResponse): LibrarySettings {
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
  useSourceSettings(librarySettingsService, editable, 'Adventure sources saved.')
</script>

<template>
  <div class="space-y-6">
    <PageHeader
      title="Adventure sources"
      description="Where players browse adventures to download. Sources set here are shared and cannot be changed by players."
    />

    <p v-if="loadError" class="wb-body text-wb-danger-text" role="alert">{{ loadError }}</p>
    <div v-else-if="isLoading || !settings || !builtin" class="flex justify-center py-10">
      <UiSpinner label="Loading adventure sources" />
    </div>

    <LibrarySourceCards v-else v-model="settings" :builtin="builtin" content="adventures">
      <ContentRatingPolicyCard v-model="settings" />
    </LibrarySourceCards>

    <UiSaveBar :dirty="isDirty" :count="changedCount" :saving="isSaving" @save="save" @discard="reset" />
  </div>
</template>
