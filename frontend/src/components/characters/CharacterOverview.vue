<script setup lang="ts">
/** All library characters as cards, with "New character" and the `.twe` import. */
import { ref } from 'vue'
import { Plus, Upload, UserRound } from 'lucide-vue-next'
import type { LibraryCharacter } from '@/types/heroes'
import { getImageUrl } from '@/utils/game_icons'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'

const props = defineProps<{
  characters: LibraryCharacter[]
  loading: boolean
  importing: boolean
  limit: number
}>()

const emit = defineEmits<{ open: [id: string]; create: []; import: [file: File] }>()

const fileInput = ref<HTMLInputElement | null>(null)

function portrait(character: LibraryCharacter): string {
  const url = character.sheet.profile_image
  return url ? getImageUrl(url) || url : ''
}

function pickFile(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (file) emit('import', file)
}
</script>

<template>
  <PageHeader title="My characters" description="Heroes of your own; adventures that let you choose a hero offer them too.">
    <template #actions>
      <UiButton size="sm" :icon="Upload" :loading="props.importing" @click="fileInput?.click()">Import .twe</UiButton>
      <UiButton size="sm" variant="primary" :icon="Plus" :disabled="props.characters.length >= props.limit" @click="emit('create')">
        New character
      </UiButton>
    </template>
  </PageHeader>
  <input ref="fileInput" type="file" accept=".twe,application/zip" class="hidden" @change="pickFile" />

  <div v-if="props.loading" class="flex justify-center py-12"><UiSpinner /></div>
  <UiEmptyState
    v-else-if="!props.characters.length"
    :icon="UserRound"
    title="No characters yet"
    description="Create a hero or import a .twe file exported from TaleWeaver."
  >
    <template #action>
      <UiButton size="sm" variant="primary" :icon="Plus" @click="emit('create')">New character</UiButton>
    </template>
  </UiEmptyState>
  <div v-else class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
    <button
      v-for="character in props.characters"
      :key="character.id"
      type="button"
      class="flex gap-4 rounded-xl border border-wb-line bg-wb-surface p-3 text-left hover:border-wb-line-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
      @click="emit('open', character.id)"
    >
      <span class="flex h-28 w-20 shrink-0 items-center justify-center overflow-hidden rounded-md bg-wb-sunken">
        <img v-if="portrait(character)" :src="portrait(character)" alt="" class="h-full w-full object-cover" />
        <UserRound v-else class="h-6 w-6 text-wb-muted" />
      </span>
      <span class="min-w-0 flex-1 space-y-1">
        <span class="wb-subheading block truncate">{{ character.sheet.name }}</span>
        <span class="wb-hint block truncate">{{ character.sheet.role || 'No role' }}</span>
        <span v-if="character.sheet.teaser" class="wb-body line-clamp-2 text-wb-muted">{{ character.sheet.teaser }}</span>
        <span v-if="character.sheet.tags.length" class="flex flex-wrap gap-1 pt-1">
          <UiBadge v-for="tag in character.sheet.tags.slice(0, 4)" :key="tag">{{ tag }}</UiBadge>
        </span>
      </span>
    </button>
  </div>
  <p v-if="props.characters.length >= props.limit" class="wb-hint">Your library is full ({{ props.limit }} characters).</p>
</template>
