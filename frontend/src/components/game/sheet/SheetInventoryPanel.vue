<script setup lang="ts">
/**
 * SheetInventoryPanel — Backpack grid of the character sheet.
 */
import { computed } from 'vue'
import type { InventoryItem } from '@/types'
import { getItemIcon, getTypeColor, getImageUrl } from '@/utils/game_icons'
import { isInteractable, isReadableItem, useBrokenImages } from './sheetItems'
import { formatResourceShort, isResourceEmpty } from './itemResource'
import { itemStackOf } from './itemStack'
import { groupInventoryItems, type InventoryGroup } from './itemGrouping'

const SLOT_COUNT = 24

const props = defineProps<{
  items: InventoryItem[]
  isDebug?: boolean
  /** Footer text instead of the default click hints (e.g. on the companion's page). */
  hint?: string
}>()

const emit = defineEmits<{
  activate: [item: any]
  itemHover: [item: any, event: MouseEvent]
  itemLeave: []
  itemContextmenu: [item: any, event: MouseEvent]
}>()

const { showImage, handleImageError } = useBrokenImages()

const groups = computed<InventoryGroup<InventoryItem>[]>(() => groupInventoryItems(props.items ?? []))

const groupAt = (idx: number): InventoryGroup<InventoryItem> | undefined => groups.value[idx - 1]
const itemAt = (idx: number): any => groupAt(idx)?.item

function buildContextItem(group: InventoryGroup<InventoryItem>) {
  return {
    ...group.item,
    entity_type: 'ITEM',
    group_count: group.count,
    is_stack: itemStackOf(group.item) !== null,
    group_item_ids: group.items.map((entry) => String(entry?.id || '').trim()).filter(Boolean),
  }
}
</script>

<template>
  <div class="flex flex-col h-full">
    <div class="flex items-center justify-between gap-2 mb-3 sm:mb-4 shrink-0">
      <h4 class="tw-panel-title tw-muted">Backpack Contents</h4>
      <div class="tw-muted text-xxs sm:text-xs font-mono font-bold">
        <span class="tw-dialog-eyebrow">{{ groups.length }}</span> / {{ SLOT_COUNT }} slots used
        <span v-if="props.items.length !== groups.length" class="opacity-75">({{ props.items.length }} items)</span>
      </div>
    </div>

    <div class="grid grid-cols-4 sm:grid-cols-6 lg:grid-cols-8 gap-2 sm:gap-3.5">
      <div
        v-for="idx in SLOT_COUNT"
        :key="idx"
        class="aspect-square flex items-center justify-center transition-all relative group"
        :class="[
          itemAt(idx) ? 'tw-card tw-dialog-slot-filled' : 'tw-dialog-slot',
          itemAt(idx) ? (isInteractable(itemAt(idx)) ? 'cursor-pointer active:scale-95' : 'cursor-help') : '',
          itemAt(idx)?.quest_item ? 'tw-quest-item' : ''
        ]"
        @click="itemAt(idx) && emit('activate', itemAt(idx))"
        @mouseenter="itemAt(idx) && emit('itemHover', { ...itemAt(idx), entity_type: 'ITEM' }, $event)"
        @mouseleave="emit('itemLeave')"
        @contextmenu.prevent="groupAt(idx) && emit('itemContextmenu', buildContextItem(groupAt(idx)!), $event)"
      >
        <template v-if="itemAt(idx)">
          <!-- READ/NOTE tag -->
          <div
            v-if="isReadableItem(itemAt(idx))"
            class="absolute top-1 left-1 z-20 px-1 rounded text-[7px] sm:text-[8px] font-black tracking-wide border leading-none"
            :class="Boolean(itemAt(idx).is_read) ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40' : 'bg-amber-500/20 text-amber-200 border-amber-500/40'"
          >
            {{ Boolean(itemAt(idx).is_read) ? 'READ' : 'NOTE' }}
          </div>

          <div v-if="itemAt(idx).quest_item || (groupAt(idx)?.count ?? 1) > 1" class="absolute top-1 right-1 z-20 flex items-center gap-1">
            <span v-if="itemAt(idx).quest_item" class="tw-quest-tag">Quest</span>
            <span
              v-if="(groupAt(idx)?.count ?? 1) > 1"
              class="px-1 rounded bg-slate-950/90 text-slate-100 border border-white/25 text-[8px] sm:text-[9px] font-mono font-bold leading-tight"
            >
              ×{{ groupAt(idx)!.count }}
            </span>
          </div>

          <div v-if="showImage(itemAt(idx).image_url)" class="w-full h-full p-1.5 sm:p-2">
            <img
              :src="getImageUrl(itemAt(idx).image_url)"
              class="w-full h-full object-cover object-top rounded-lg transition-transform group-hover:scale-105"
              @error="handleImageError(itemAt(idx).image_url)"
            />
          </div>
          <i
            v-else
            :class="['ra text-2xl sm:text-3xl transition-transform group-hover:scale-110', getItemIcon(itemAt(idx).item_type), getTypeColor(itemAt(idx).item_type)]"
          ></i>

          <div
            v-if="formatResourceShort(itemAt(idx))"
            class="absolute bottom-1 left-1 z-20 px-1 rounded text-[8px] sm:text-[9px] font-mono font-bold leading-tight border"
            :class="isResourceEmpty(itemAt(idx)) ? 'bg-rose-950/90 text-rose-300 border-rose-500/60' : 'bg-black/80 text-amber-200 border-amber-500/40'"
          >
            {{ formatResourceShort(itemAt(idx)) }}
          </div>

          <div v-if="props.isDebug" class="absolute bottom-1 right-1 px-1 bg-black/75 rounded text-[7px] font-mono text-amber-300 opacity-70">
            {{ itemAt(idx).id || itemAt(idx).key }}
          </div>
        </template>

        <div v-else class="text-[10px] font-mono opacity-40 select-none">
          {{ idx }}
        </div>
      </div>
    </div>

    <div class="tw-dialog-divider tw-muted mt-4 pt-3 border-t flex items-center justify-between text-xxs flex-wrap gap-2">
      <span v-if="props.hint">💡 {{ props.hint }}</span>
      <template v-else>
        <span>💡 Click item to equip, consume, open, or read.</span>
        <span>Right-click or hold for actions.</span>
      </template>
    </div>
  </div>
</template>

<style scoped>
.ra { font-family: 'rpgawesome' !important; display: inline-block; line-height: 1; text-align: center; }
</style>
