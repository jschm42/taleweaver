<script setup lang="ts">
import PageHeader from '@/components/workbench/PageHeader.vue'
import LibrarySourceCards from '@/components/admin/LibrarySourceCards.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiField from '@/components/ui/UiField.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import { useSourceSettings } from '@/composables/useSourceSettings'
import {
  librarySettingsService,
  type LibrarySettings,
  type LibrarySettingsResponse,
} from '@/services/librarySettingsService'
import { AGE_RATING_OPTIONS } from '@/utils/contentRating'

function editable(value: LibrarySettingsResponse): LibrarySettings {
  return {
    builtin_enabled: value.builtin_enabled,
    default_source_id: value.default_source_id,
    sources: value.sources.map(({ id, name, url }) => ({ id, name, url })),
    max_age_rating: value.max_age_rating ?? 12,
    allow_unrated: value.allow_unrated ?? false,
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
      <UiCard
        title="Content rating policy"
        description="Controls which adventures and card packages appear in the libraries and which adventure files may be imported."
      >
        <div class="space-y-5">
          <UiField
            label="Maximum allowed age rating"
            hint="Content rated above this limit is hidden in the libraries; adventures above it are rejected on import."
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
            label="Allow unrated content"
            description="Show unrated adventures and card packages in the libraries, and allow importing unrated adventures."
          />
        </div>
      </UiCard>
    </LibrarySourceCards>

    <UiSaveBar :dirty="isDirty" :count="changedCount" :saving="isSaving" @save="save" @discard="reset" />
  </div>
</template>
