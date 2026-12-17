<script setup lang="ts">
/**
 * The adventure's items as a table: image, name and ID, type, place or holder, marks and the
 * item menu. A click (or Enter) on a row opens the item.
 */
import { computed, ref } from 'vue'
import { ArrowDown, ArrowUp, Copy, Download, FileDown, MapPin, Pencil, RefreshCw, Shapes, Trash2, Upload, Wand2 } from 'lucide-vue-next'
import { useItemHolders } from '@/composables/editor/useItemHolders'
import { getItemIcon, getTypeColor } from '@/utils/game_icons'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiMenu, { type MenuItem } from '@/components/ui/UiMenu.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import { holderNames } from './itemHolders'
import { itemTypeLabel, itemTypeOf, type ListedItem } from './itemList'

export interface ItemRow extends ListedItem {
  description?: string | null
  image_url?: string | null
  current_scene_id?: string | null
}

type SortKey = 'name' | 'id' | 'type' | 'place'

const props = defineProps<{
  items: ItemRow[]
  sceneName: (sceneId: string | null | undefined) => string
  imageUrl: (path: string | null | undefined) => string
  marksOf: (item: ItemRow) => string[]
  isGenerating: (id: string) => boolean
}>()

const emit = defineEmits<{
  (e: 'quick-regen', kind: string, id: string): void
  (e: 'open-regen-dialog', kind: string, id: string, label: string): void
  (e: 'open-upload-picker', kind: string, id: string, label: string): void
  (e: 'download-asset', path: string, label: string): void
  (e: 'open-text-edit', kind: string, id: string, label: string, description: string): void
  (e: 'request-change-item-type', itemId: string, name: string, currentItemType: string): void
  (e: 'request-move-item-to-scene', itemId: string, name: string, currentSceneId: string): void
  (e: 'request-delete-item', itemId: string, name: string): void
  (e: 'export-entity', kind: 'item', id: string, label: string): void
  (e: 'duplicate-entity', kind: 'item', id: string): void
}>()

const COLUMNS: { key: SortKey; label: string }[] = [
  { key: 'name', label: 'Name' },
  { key: 'id', label: 'ID' },
  { key: 'type', label: 'Type' },
  { key: 'place', label: 'Place' },
]

const { holders } = useItemHolders()
const sortKey = ref<SortKey>('name')
const ascending = ref(true)

const isRecipe = (item: ItemRow): boolean => itemTypeOf(item) === 'CONSTRUCTABLE'

function placeOf(item: ItemRow): string {
  if (isRecipe(item)) return 'Never in the world'
  const held = holders.value.get(item.id)
  return held ? `Held by ${holderNames(held)}` : props.sceneName(item.current_scene_id)
}

const rows = computed(() => {
  const all = props.items.map((item) => ({
    item,
    name: item.name || item.id,
    id: item.id,
    type: itemTypeLabel(itemTypeOf(item)),
    place: placeOf(item),
  }))
  all.sort((a, b) => a[sortKey.value].localeCompare(b[sortKey.value]) || a.name.localeCompare(b.name))
  return ascending.value ? all : all.reverse()
})

function sortBy(key: SortKey): void {
  ascending.value = sortKey.value === key ? !ascending.value : true
  sortKey.value = key
}

function ariaSort(key: SortKey): 'ascending' | 'descending' | 'none' {
  if (sortKey.value !== key) return 'none'
  return ascending.value ? 'ascending' : 'descending'
}

function open(item: ItemRow): void {
  emit('open-text-edit', 'object', item.id, item.name || item.id, item.description || '')
}

function imageMenu(item: ItemRow, name: string): MenuItem[] {
  const image = item.image_url
  return [
    { label: 'Regenerate image', icon: RefreshCw, tone: 'ai', separated: true, onSelect: () => emit('quick-regen', 'object', item.id) },
    { label: 'Regenerate with prompt', icon: Wand2, tone: 'ai', onSelect: () => emit('open-regen-dialog', 'object', item.id, name) },
    { label: 'Upload image', icon: Upload, onSelect: () => emit('open-upload-picker', 'object', item.id, name) },
    ...(image ? [{ label: 'Download image', icon: Download, onSelect: () => emit('download-asset', image, `${name}_image`) }] : []),
  ]
}

function menuOf(item: ItemRow): MenuItem[] {
  const name = item.name || item.id
  const inWorld = !isRecipe(item)
  return [
    { label: 'Edit details', icon: Pencil, onSelect: () => open(item) },
    { label: 'Change type', icon: Shapes, onSelect: () => emit('request-change-item-type', item.id, name, itemTypeOf(item)) },
    ...(inWorld
      ? [{ label: 'Move to scene', icon: MapPin, onSelect: () => emit('request-move-item-to-scene', item.id, name, item.current_scene_id || '') }]
      : []),
    { label: 'Duplicate', icon: Copy, onSelect: () => emit('duplicate-entity', 'item', item.id) },
    { label: 'Export (.twe)', icon: FileDown, onSelect: () => emit('export-entity', 'item', item.id, name) },
    ...(inWorld ? imageMenu(item, name) : []),
    { label: 'Delete', icon: Trash2, tone: 'danger', separated: true, onSelect: () => emit('request-delete-item', item.id, name) },
  ]
}
</script>

<template>
  <div class="overflow-x-auto rounded-xl border border-wb-line bg-wb-surface">
    <table class="w-full min-w-[48rem] border-collapse text-left">
      <thead class="border-b border-wb-line">
        <tr class="wb-label text-wb-muted">
          <th v-for="column in COLUMNS" :key="column.key" scope="col" class="px-3 py-2" :aria-sort="ariaSort(column.key)">
            <button
              type="button"
              class="flex items-center gap-1 rounded-md hover:text-wb-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
              @click="sortBy(column.key)"
            >
              {{ column.label }}
              <component :is="ascending ? ArrowUp : ArrowDown" v-if="sortKey === column.key" class="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </th>
          <th scope="col" class="px-3 py-2">Marks</th>
          <th scope="col" class="px-3 py-2"><span class="sr-only">Actions</span></th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="row in rows"
          :key="row.id"
          tabindex="0"
          class="cursor-pointer border-b border-wb-line last:border-b-0 hover:bg-wb-raised focus-visible:bg-wb-raised focus-visible:outline-none"
          @click="open(row.item)"
          @keydown.enter.self="open(row.item)"
        >
          <td class="px-3 py-2">
            <span class="flex items-center gap-3">
              <span class="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-md bg-wb-raised">
                <UiSpinner v-if="props.isGenerating(row.id)" size="sm" />
                <img v-else-if="row.item.image_url && !isRecipe(row.item)" :src="props.imageUrl(row.item.image_url)" alt="" loading="lazy" class="h-full w-full object-cover" />
                <i v-else :class="['ra text-xl', getItemIcon(itemTypeOf(row.item)), getTypeColor(itemTypeOf(row.item))]" aria-hidden="true"></i>
              </span>
              <span class="wb-subheading">{{ row.name }}</span>
            </span>
          </td>
          <td class="wb-mono px-3 py-2">{{ row.id }}</td>
          <td class="wb-body whitespace-nowrap px-3 py-2">{{ row.type }}</td>
          <td class="wb-body px-3 py-2">{{ row.place }}</td>
          <td class="px-3 py-2">
            <span class="flex flex-wrap gap-1">
              <UiBadge v-for="mark in props.marksOf(row.item)" :key="mark">{{ mark }}</UiBadge>
            </span>
          </td>
          <td class="px-3 py-2 text-right" @click.stop>
            <UiMenu :items="menuOf(row.item)" :label="`Actions for ${row.name}`" />
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
