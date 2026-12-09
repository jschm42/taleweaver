<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Lock, Plus, Trash2 } from 'lucide-vue-next'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import { ownSourceLocalId, type UseLibrarySourcesResult } from '@/composables/useLibrarySources'
import type { OwnLibrarySourceInput } from '@/types/adventureLibrary'

/**
 * Lets the player add and remove their own adventure library sources. Sources set by the
 * server are listed read-only. Saves once; closing without saving drops the changes.
 */
const open = defineModel<boolean>('open', { default: false })

const props = defineProps<{
  sources: UseLibrarySourcesResult
  save: (sources: OwnLibrarySourceInput[]) => Promise<boolean>
}>()

interface DraftRow {
  key: number
  id?: string
  name: string
  url: string
}

const MAX_OWN_SOURCES = 10
const rows = ref<DraftRow[]>([])
let nextKey = 0

const sharedSources = computed(() => props.sources.sources.value.filter((source) => !source.editable))
const isSaving = computed(() => props.sources.isSavingSources.value)
const canAdd = computed(() => rows.value.length < MAX_OWN_SOURCES)
const incomplete = computed(() => rows.value.some((row) => !row.name.trim() || !row.url.trim()))

function resetDraft(): void {
  rows.value = props.sources.ownSources.value.map((source) => ({
    key: nextKey++,
    id: ownSourceLocalId(source.id),
    name: source.name,
    url: source.url,
  }))
}

watch(open, (isOpen) => {
  if (isOpen) {
    props.sources.clearSourcesError()
    resetDraft()
  }
}, { immediate: true })

function addRow(): void {
  if (canAdd.value) {
    rows.value = [...rows.value, { key: nextKey++, name: '', url: '' }]
  }
}

function removeRow(key: number): void {
  rows.value = rows.value.filter((row) => row.key !== key)
}

async function submit(): Promise<void> {
  if (incomplete.value || isSaving.value) {
    return
  }
  const payload = rows.value.map(({ id, name, url }) => ({ id, name: name.trim(), url: url.trim() }))
  if (await props.save(payload)) {
    open.value = false
  }
}
</script>

<template>
  <UiModal
    v-model:open="open"
    title="Library sources"
    description="Add any server that publishes adventures in the TaleWeaver library format."
    size="lg"
    :persistent="isSaving"
  >
    <form id="library-sources-form" class="space-y-5" @submit.prevent="submit">
      <section v-if="sharedSources.length > 0" class="space-y-2">
        <h3 class="wb-subheading">Provided by this server</h3>
        <ul class="space-y-1">
          <li v-for="source in sharedSources" :key="source.id" class="flex items-center gap-2 wb-hint">
            <Lock class="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
            <span class="font-medium text-wb-body">{{ source.name }}</span>
            <span class="wb-mono truncate">{{ source.url }}</span>
          </li>
        </ul>
      </section>

      <section class="space-y-3">
        <h3 class="wb-subheading">My sources</h3>
        <p v-if="rows.length === 0" class="wb-hint">You have not added a source yet.</p>
        <div v-for="(row, index) in rows" :key="row.key" class="grid grid-cols-[1fr_2fr_auto] items-end gap-2">
          <UiField :label="`Name ${index + 1}`">
            <template #default="{ id }">
              <UiInput :id="id" v-model="row.name" placeholder="Friends' adventures" :disabled="isSaving" />
            </template>
          </UiField>
          <UiField label="URL">
            <template #default="{ id }">
              <UiInput
                :id="id"
                v-model="row.url"
                type="url"
                mono
                placeholder="https://github.com/owner/repository"
                :disabled="isSaving"
              />
            </template>
          </UiField>
          <UiIconButton :icon="Trash2" label="Remove source" variant="danger" :disabled="isSaving" @click="removeRow(row.key)" />
        </div>
        <UiButton variant="secondary" size="sm" :icon="Plus" :disabled="!canAdd || isSaving" @click="addRow">
          Add source
        </UiButton>
        <p class="wb-hint">
          A GitHub repository address is turned into its raw file address. Only https addresses on the public internet work.
        </p>
      </section>

      <UiNotice v-if="sources.sourcesError.value" tone="danger">{{ sources.sourcesError.value }}</UiNotice>
    </form>

    <template #footer>
      <UiButton variant="secondary" :disabled="isSaving" @click="open = false">Cancel</UiButton>
      <UiButton type="submit" form="library-sources-form" :loading="isSaving" :disabled="incomplete">
        Save sources
      </UiButton>
    </template>
  </UiModal>
</template>
