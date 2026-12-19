<script setup lang="ts">
import PageHeader from '@/components/workbench/PageHeader.vue'
import LibrarySourceCards from '@/components/admin/LibrarySourceCards.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import { useSourceSettings } from '@/composables/useSourceSettings'
import {
  cardLibrarySettingsService,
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

const { settings, builtin, isLoading, loadError, isDirty, changedCount, isSaving, reset, save } =
  useSourceSettings(cardLibrarySettingsService, editable, 'Card sources saved.')
</script>

<template>
  <div class="space-y-6">
    <PageHeader
      title="Card sources"
      description="Where players browse Talewyrd cards and decks. The age rating limit is set under Adventure sources."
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
    />

    <UiSaveBar :dirty="isDirty" :count="changedCount" :saving="isSaving" @save="save" @discard="reset" />
  </div>
</template>
