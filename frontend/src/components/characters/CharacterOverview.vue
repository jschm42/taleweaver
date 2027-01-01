<script setup lang="ts">
/**
 * All library characters, with "New character" and the `.twe` import. Two views: portrait tiles
 * (hover or focus shows a larger preview with the bio) and a table; the chosen view is
 * remembered in the browser. Filters: part of the name, and tags a character must all carry.
 */
import { computed, ref, watch } from 'vue'
import { Copy, FilterX, MessageSquarePlus, Plus, Upload, UserRound } from 'lucide-vue-next'
import type { DefaultCharacter, LibraryCharacter } from '@/types/heroes'
import { getImageUrl } from '@/utils/game_icons'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiMultiCombobox from '@/components/ui/UiMultiCombobox.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import CharacterPreview from './CharacterPreview.vue'
import CharacterTable from './CharacterTable.vue'
import CharacterTile from './CharacterTile.vue'
import { filterCharacters, libraryTags } from './characterFilter'

type View = 'tiles' | 'table'

const VIEW_KEY = 'tw.characters.view'

const props = defineProps<{
  characters: LibraryCharacter[]
  defaults: DefaultCharacter[]
  loading: boolean
  importing: boolean
  importingDefault: string
  limit: number
}>()

const emit = defineEmits<{ open: [id: string]; create: []; chat: []; import: [file: File]; importDefault: [entry: DefaultCharacter] }>()

const fileInput = ref<HTMLInputElement | null>(null)
const view = ref<View>(localStorage.getItem(VIEW_KEY) === 'table' ? 'table' : 'tiles')
const nameFilter = ref('')
const tagFilter = ref<string[]>([])
const previewed = ref<{ character: LibraryCharacter; anchor: HTMLElement } | null>(null)

watch(view, (value) => {
  localStorage.setItem(VIEW_KEY, value)
  previewed.value = null
})

const viewOptions = [
  { value: 'tiles' as const, label: 'Tiles' },
  { value: 'table' as const, label: 'Table' },
]
const tags = computed(() => libraryTags(props.characters))
const shown = computed(() => filterCharacters(props.characters, { name: nameFilter.value ?? '', tags: tagFilter.value }))
const filtering = computed(() => Boolean((nameFilter.value ?? '').trim() || tagFilter.value.length))
// A filtered-out tile never sends its mouseleave: close its preview.
watch(shown, () => {
  previewed.value = null
})

function portrait(character: LibraryCharacter): string {
  const url = character.sheet.profile_image
  return url ? getImageUrl(url) || url : ''
}

function preview(character: LibraryCharacter, anchor: HTMLElement | null): void {
  previewed.value = anchor ? { character, anchor } : null
}

function clearFilters(): void {
  nameFilter.value = ''
  tagFilter.value = []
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
      <UiButton v-if="props.characters.length" size="sm" :icon="MessageSquarePlus" @click="emit('chat')">New chat</UiButton>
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
  <template v-else>
    <div class="flex flex-wrap items-end gap-4">
      <UiField label="Name" class="w-full sm:w-56">
        <UiInput v-model="nameFilter" type="search" size="sm" placeholder="Search by name" />
      </UiField>
      <UiField label="Tags" class="w-full sm:w-72">
        <UiMultiCombobox v-model="tagFilter" :options="tags" :allow-custom="false" placeholder="Any tag" />
      </UiField>
      <UiButton v-if="filtering" size="sm" variant="ghost" :icon="FilterX" @click="clearFilters">Clear filters</UiButton>
      <span class="wb-hint ml-auto self-center">{{ shown.length }} of {{ props.characters.length }}</span>
      <UiSegmented v-model="view" :options="viewOptions" label="View" class="self-center" />
    </div>

    <UiEmptyState v-if="!shown.length" :icon="FilterX" title="No character matches" description="Change or clear the filters.">
      <template #action>
        <UiButton size="sm" @click="clearFilters">Clear filters</UiButton>
      </template>
    </UiEmptyState>
    <div v-else-if="view === 'tiles'" class="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5">
      <CharacterTile
        v-for="character in shown"
        :key="character.id"
        :character="character"
        :portrait="portrait(character)"
        @open="emit('open', $event)"
        @preview="preview(character, $event)"
      />
    </div>
    <CharacterTable v-else :characters="shown" :portrait-of="portrait" @open="emit('open', $event)" />
  </template>
  <p v-if="props.characters.length >= props.limit" class="wb-hint">Your library is full ({{ props.limit }} characters).</p>

  <section v-if="!props.loading && props.defaults.length > 0" class="mt-8 space-y-3">
    <div>
      <h2 class="wb-subheading text-wb-text">Default characters</h2>
      <p class="wb-hint">Come with the server. You get your own copy, which you can edit or delete freely.</p>
    </div>
    <div class="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5">
      <article
        v-for="entry in props.defaults"
        :key="entry.key"
        class="flex flex-col overflow-hidden rounded-xl border border-wb-line bg-wb-surface"
      >
        <div class="aspect-[2/3] overflow-hidden border-b border-wb-line bg-wb-canvas">
          <img v-if="entry.image_url" :src="entry.image_url" alt="" class="h-full w-full object-cover object-top" />
          <div v-else class="flex h-full w-full items-center justify-center text-wb-muted">
            <UserRound class="h-10 w-10" aria-hidden="true" />
          </div>
        </div>
        <div class="flex flex-1 flex-col gap-2 p-3">
          <div class="min-w-0 flex-1 space-y-0.5">
            <h3 class="wb-subheading truncate">{{ entry.name }}</h3>
            <p v-if="entry.role" class="wb-hint truncate">{{ entry.role }}</p>
            <p v-if="entry.teaser" class="wb-hint line-clamp-2">{{ entry.teaser }}</p>
          </div>
          <UiButton
            size="sm"
            :icon="Copy"
            :loading="props.importingDefault === entry.key"
            :disabled="props.importingDefault !== '' || props.characters.length >= props.limit"
            @click="emit('importDefault', entry)"
          >
            Copy to my characters
          </UiButton>
        </div>
      </article>
    </div>
  </section>

  <CharacterPreview
    :character="previewed?.character ?? null"
    :anchor="previewed?.anchor ?? null"
    :portrait="previewed ? portrait(previewed.character) : ''"
  />
</template>
