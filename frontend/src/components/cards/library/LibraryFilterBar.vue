<script setup lang="ts">
import { computed } from 'vue'
import type { CardLibraryFilters, LibraryPackageKind } from '@/types/cardLibrary'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSelect from '@/components/ui/UiSelect.vue'

const filters = defineModel<CardLibraryFilters>({ required: true })

const props = defineProps<{ tab: LibraryPackageKind; languages: string[] }>()

const KIND_OPTIONS = [
  { value: '', label: 'All kinds' },
  { value: 'FIGHTER', label: 'Fighters' },
  { value: 'TRICK', label: 'Tricks' },
  { value: 'SEAL', label: 'Seals' },
]

const RARITY_OPTIONS = [
  { value: '', label: 'All rarities' },
  { value: 'COMMON', label: 'Common' },
  { value: 'UNCOMMON', label: 'Uncommon' },
  { value: 'RARE', label: 'Rare' },
  { value: 'LEGENDARY', label: 'Legendary' },
]

const VARIANT_OPTIONS = [
  { value: '', label: 'All variants' },
  { value: 'standard', label: 'Standard' },
  { value: 'quick', label: 'Quick match' },
]

const languageOptions = computed(() => [
  { value: '', label: 'All languages' },
  ...props.languages.map((language) => ({ value: language, label: language })),
])

function update(change: Partial<CardLibraryFilters>): void {
  filters.value = { ...filters.value, ...change }
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-3">
    <UiInput
      class="min-w-48 flex-1"
      aria-label="Search the library"
      placeholder="Title, author or card name"
      :model-value="filters.search"
      @update:model-value="update({ search: String($event) })"
    />
    <UiSelect
      class="w-32"
      aria-label="Card kind"
      :model-value="filters.kind"
      :options="KIND_OPTIONS"
      @update:model-value="update({ kind: $event as CardLibraryFilters['kind'] })"
    />
    <UiSelect
      class="w-32"
      aria-label="Rarity"
      :model-value="filters.rarity"
      :options="RARITY_OPTIONS"
      @update:model-value="update({ rarity: $event as CardLibraryFilters['rarity'] })"
    />
    <UiSelect
      v-if="tab === 'deck'"
      class="w-36"
      aria-label="Deck variant"
      :model-value="filters.variant"
      :options="VARIANT_OPTIONS"
      @update:model-value="update({ variant: $event as CardLibraryFilters['variant'] })"
    />
    <UiSelect
      v-if="languages.length > 1"
      class="w-36"
      aria-label="Language"
      :model-value="filters.language"
      :options="languageOptions"
      @update:model-value="update({ language: String($event) })"
    />
    <UiCheckbox
      label="Installed"
      :model-value="filters.installedOnly"
      @update:model-value="update({ installedOnly: Boolean($event) })"
    />
  </div>
</template>
