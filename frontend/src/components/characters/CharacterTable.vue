<script setup lang="ts">
/**
 * The library characters as a table: portrait, name and role, tags, vitals, attributes and the
 * last change. A click (or Enter) on a row opens the character. Sorted by name or last change.
 */
import { computed, ref } from 'vue'
import { ArrowDown, ArrowUp, UserRound } from 'lucide-vue-next'
import type { LibraryCharacter } from '@/types/heroes'
import { formatRelative } from '@/utils/relativeTime'
import UiBadge from '@/components/ui/UiBadge.vue'

type SortKey = 'name' | 'updated'

const props = defineProps<{
  characters: LibraryCharacter[]
  portraitOf: (character: LibraryCharacter) => string
}>()

const emit = defineEmits<{ open: [id: string] }>()

const sortKey = ref<SortKey>('name')
const ascending = ref(true)

const rows = computed(() => {
  const sorted = [...props.characters].sort((a, b) =>
    sortKey.value === 'name'
      ? (a.sheet.name || '').localeCompare(b.sheet.name || '')
      : a.updated_at.localeCompare(b.updated_at),
  )
  return ascending.value ? sorted : sorted.reverse()
})

const ATTRIBUTES = [
  { key: 'strength', label: 'STR' },
  { key: 'dexterity', label: 'DEX' },
  { key: 'intelligence', label: 'INT' },
  { key: 'wisdom', label: 'WIS' },
  { key: 'charisma', label: 'CHA' },
  { key: 'armor_class', label: 'AC' },
] as const

function sortBy(key: SortKey): void {
  if (sortKey.value === key) ascending.value = !ascending.value
  else {
    sortKey.value = key
    ascending.value = key === 'name'
  }
}

function ariaSort(key: SortKey): 'ascending' | 'descending' | 'none' {
  if (sortKey.value !== key) return 'none'
  return ascending.value ? 'ascending' : 'descending'
}
</script>

<template>
  <div class="overflow-x-auto rounded-xl border border-wb-line bg-wb-surface">
    <table class="w-full min-w-[56rem] border-collapse text-left">
      <thead class="border-b border-wb-line">
        <tr class="wb-label text-wb-muted">
          <th scope="col" class="px-3 py-2" :aria-sort="ariaSort('name')">
            <button type="button" class="flex items-center gap-1 rounded-md hover:text-wb-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent" @click="sortBy('name')">
              Character
              <component :is="ascending ? ArrowUp : ArrowDown" v-if="sortKey === 'name'" class="h-3.5 w-3.5" />
            </button>
          </th>
          <th scope="col" class="px-3 py-2">Tags</th>
          <th scope="col" class="px-3 py-2 text-right">HP</th>
          <th scope="col" class="px-3 py-2 text-right">STA</th>
          <th scope="col" class="px-3 py-2 text-right">MP</th>
          <th v-for="attribute in ATTRIBUTES" :key="attribute.key" scope="col" class="px-2 py-2 text-right">{{ attribute.label }}</th>
          <th scope="col" class="px-3 py-2" :aria-sort="ariaSort('updated')">
            <button type="button" class="flex items-center gap-1 rounded-md hover:text-wb-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent" @click="sortBy('updated')">
              Changed
              <component :is="ascending ? ArrowUp : ArrowDown" v-if="sortKey === 'updated'" class="h-3.5 w-3.5" />
            </button>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="character in rows"
          :key="character.id"
          tabindex="0"
          class="cursor-pointer border-b border-wb-line last:border-b-0 hover:bg-wb-raised focus-visible:bg-wb-raised focus-visible:outline-none"
          @click="emit('open', character.id)"
          @keydown.enter="emit('open', character.id)"
        >
          <td class="px-3 py-2">
            <span class="flex items-center gap-3">
              <span class="flex h-14 w-10 shrink-0 items-center justify-center overflow-hidden rounded-md bg-wb-raised">
                <img v-if="props.portraitOf(character)" :src="props.portraitOf(character)" alt="" loading="lazy" class="h-full w-full object-cover object-top" />
                <UserRound v-else class="h-5 w-5 text-wb-faint" />
              </span>
              <span class="min-w-0">
                <span class="wb-subheading block truncate">{{ character.sheet.name || 'Unnamed' }}</span>
                <span class="wb-hint block truncate">{{ character.sheet.role || 'No role' }}</span>
              </span>
            </span>
          </td>
          <td class="px-3 py-2">
            <span class="flex flex-wrap gap-1">
              <UiBadge v-for="tag in character.sheet.tags" :key="tag">{{ tag }}</UiBadge>
            </span>
          </td>
          <td class="wb-body px-3 py-2 text-right tabular-nums">{{ character.sheet.hp }}</td>
          <td class="wb-body px-3 py-2 text-right tabular-nums">{{ character.sheet.stamina }}</td>
          <td class="wb-body px-3 py-2 text-right tabular-nums">{{ character.sheet.mana }}</td>
          <td v-for="attribute in ATTRIBUTES" :key="attribute.key" class="wb-body px-2 py-2 text-right tabular-nums">
            {{ character.sheet[attribute.key] }}
          </td>
          <td class="wb-hint whitespace-nowrap px-3 py-2">{{ formatRelative(character.updated_at) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
