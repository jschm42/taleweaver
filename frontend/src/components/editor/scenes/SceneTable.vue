<script setup lang="ts">
/**
 * The adventure's scenes as a table: picture, name, ID, region, number of exits, characters and
 * items, marks and the scene menu. A click (or Enter) on a row opens the scene.
 */
import { computed } from 'vue'
import { useTableSort } from '@/composables/useTableSort'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiMenu, { type MenuItem } from '@/components/ui/UiMenu.vue'
import UiSortHeader from '@/components/ui/UiSortHeader.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import SceneImage from './SceneImage.vue'
import { sceneTitle, type SceneFacts } from './sceneList'

type SortKey = 'name' | 'id' | 'region' | 'exits' | 'characters' | 'items'

const props = defineProps<{
  scenes: any[]
  factsOf: (scene: any) => SceneFacts
  regionName: (scene: any) => string
  /** Only adventures with several regions name them. */
  showRegion: boolean
  isStart: (scene: any) => boolean
  marksOf: (scene: any) => string[]
  menuOf: (scene: any) => MenuItem[]
  isGenerating: (id: string) => boolean
  imageVersion: number
}>()
const emit = defineEmits<{ open: [scene: any] }>()

const columns = computed<{ key: SortKey; label: string }[]>(() => [
  { key: 'name', label: 'Name' },
  { key: 'id', label: 'ID' },
  ...(props.showRegion ? [{ key: 'region' as const, label: 'Region' }] : []),
  { key: 'exits', label: 'Exits' },
  { key: 'characters', label: 'Characters' },
  { key: 'items', label: 'Items' },
])

function rowOf(scene: any): Record<SortKey, string | number> & { scene: any } {
  const { exits, characters, items } = props.factsOf(scene)
  return { scene, name: sceneTitle(scene), id: scene.id, region: props.regionName(scene), exits, characters, items }
}

const { sorted: rows, sortBy, orderOf } = useTableSort<SortKey, ReturnType<typeof rowOf>>(() => props.scenes.map(rowOf), 'name')
</script>

<template>
  <div class="relative overflow-x-auto rounded-xl border border-wb-line bg-wb-surface">
    <table class="w-full min-w-[48rem] border-collapse text-left">
      <thead class="border-b border-wb-line">
        <tr class="wb-label text-wb-muted">
          <UiSortHeader v-for="column in columns" :key="column.key" :label="column.label" :order="orderOf(column.key)" @sort="sortBy(column.key)" />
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
          @click="emit('open', row.scene)"
          @keydown.enter.self="emit('open', row.scene)"
        >
          <td class="px-3 py-2">
            <span class="flex items-center gap-3">
              <span class="flex h-12 w-[4.5rem] shrink-0 items-center justify-center overflow-hidden rounded-md bg-wb-raised">
                <UiSpinner v-if="props.isGenerating(row.scene.id)" size="sm" />
                <SceneImage v-else :path="row.scene.image_url" :version="props.imageVersion" />
              </span>
              <span class="wb-subheading">{{ row.name }}</span>
            </span>
          </td>
          <td class="wb-mono px-3 py-2">{{ row.id }}</td>
          <td v-if="props.showRegion" class="wb-body px-3 py-2">{{ row.region }}</td>
          <td class="wb-body px-3 py-2 tabular-nums">{{ row.exits }}</td>
          <td class="wb-body px-3 py-2 tabular-nums">{{ row.characters }}</td>
          <td class="wb-body px-3 py-2 tabular-nums">{{ row.items }}</td>
          <td class="px-3 py-2">
            <span class="flex flex-wrap gap-1">
              <UiBadge v-if="props.isStart(row.scene)" tone="accent">Start</UiBadge>
              <UiBadge v-for="mark in props.marksOf(row.scene)" :key="mark">{{ mark }}</UiBadge>
            </span>
          </td>
          <td class="px-3 py-2 text-right" @click.stop>
            <UiMenu :items="props.menuOf(row.scene)" :label="`Actions for ${row.name}`" />
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
