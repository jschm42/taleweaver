<script setup lang="ts">
/**
 * The adventure's NPCs as a table: portrait, name and role, ID, type, scene, HP, carried items,
 * marks and the character menu. A click (or Enter) on a row opens the character.
 */
import { computed } from 'vue'
import { UserRound } from 'lucide-vue-next'
import { useTableSort } from '@/composables/useTableSort'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiMenu, { type MenuItem } from '@/components/ui/UiMenu.vue'
import UiSortHeader from '@/components/ui/UiSortHeader.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import { characterTypeLabel, characterTypeOf } from './characterList'

type SortKey = 'name' | 'id' | 'type' | 'scene' | 'hp' | 'items'

const props = defineProps<{
  npcs: any[]
  sceneName: (sceneId: string | null | undefined) => string
  imageUrl: (path: string | null | undefined) => string
  marksOf: (npc: any) => string[]
  menuOf: (npc: any) => MenuItem[]
  isGenerating: (id: string) => boolean
  /** HP matter only with rules (not in chat mode). */
  showHp: boolean
}>()
const emit = defineEmits<{ open: [npc: any] }>()

const columns = computed<{ key: SortKey; label: string }[]>(() => [
  { key: 'name', label: 'Name' },
  { key: 'id', label: 'ID' },
  { key: 'type', label: 'Type' },
  { key: 'scene', label: 'Scene' },
  ...(props.showHp ? [{ key: 'hp' as const, label: 'HP' }] : []),
  { key: 'items', label: 'Items' },
])

function rowOf(npc: any): Record<SortKey, string | number> & { npc: any; hp: number; carried: string } {
  const inventory: any[] = npc.inventory ?? []
  return {
    npc,
    name: npc.name || npc.id,
    id: npc.id,
    type: characterTypeLabel(characterTypeOf(npc)),
    scene: props.sceneName(npc.current_scene_id),
    hp: Number(npc.stats?.hp ?? npc.hp ?? -1),
    items: inventory.length,
    carried: inventory.map((item) => item?.name || item?.id || item).join(', '),
  }
}

const { sorted: rows, sortBy, orderOf } = useTableSort<SortKey, ReturnType<typeof rowOf>>(() => props.npcs.map(rowOf), 'name')
</script>

<template>
  <div class="relative overflow-x-auto rounded-xl border border-wb-line bg-wb-surface">
    <table class="w-full min-w-[56rem] border-collapse text-left">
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
          @click="emit('open', row.npc)"
          @keydown.enter.self="emit('open', row.npc)"
        >
          <td class="px-3 py-2">
            <span class="flex items-center gap-3">
              <span class="flex h-14 w-10 shrink-0 items-center justify-center overflow-hidden rounded-md bg-wb-raised">
                <UiSpinner v-if="props.isGenerating(row.npc.id)" size="sm" />
                <img v-else-if="row.npc.image_url" :src="props.imageUrl(row.npc.image_url)" alt="" loading="lazy" class="h-full w-full object-cover object-top" />
                <UserRound v-else class="h-5 w-5 text-wb-faint" aria-hidden="true" />
              </span>
              <span class="min-w-0">
                <span class="wb-subheading block">{{ row.name }}</span>
                <span v-if="row.npc.role" class="wb-hint block">{{ row.npc.role }}</span>
              </span>
            </span>
          </td>
          <td class="wb-mono px-3 py-2">{{ row.id }}</td>
          <td class="wb-body whitespace-nowrap px-3 py-2">{{ row.type }}</td>
          <td class="wb-body px-3 py-2">{{ row.scene }}</td>
          <td v-if="props.showHp" class="wb-body px-3 py-2 tabular-nums">{{ row.hp < 0 ? '–' : row.hp }}</td>
          <td class="wb-hint max-w-[14rem] px-3 py-2"><span class="line-clamp-2">{{ row.carried || 'None' }}</span></td>
          <td class="px-3 py-2">
            <span class="flex flex-wrap gap-1">
              <UiBadge v-for="mark in props.marksOf(row.npc)" :key="mark">{{ mark }}</UiBadge>
            </span>
          </td>
          <td class="px-3 py-2 text-right" @click.stop>
            <UiMenu :items="props.menuOf(row.npc)" :label="`Actions for ${row.name}`" />
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
