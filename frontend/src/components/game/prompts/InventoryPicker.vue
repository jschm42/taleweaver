<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { Check, Minus, PackagePlus, Plus } from 'lucide-vue-next'
import PromptItemTile from './PromptItemTile.vue'
import { groupEntries, groupInventoryItems, groupLimit, groupReferences, type InventoryGroup } from '../sheet/itemGrouping'

/**
 * Inventory tiles inside an inline prompt: identical items group into one tile with a count,
 * and groups with count > 1 let the player choose how many to include. Used by ContainerPanel
 * ("Put In", `/container_put_items`), GivePanel ("Give", `/give_items`), and RecruitPanel.
 */
const props = withDefaults(defineProps<{
  inventoryItems: any[]
  excludeId?: string
  busy?: boolean
  /** Optional maximum number of items that can be selected at once (e.g. remaining container capacity). */
  maxSelect?: number | null
  /** Hint above the tiles. */
  hint?: string
  /** Hint when nothing can be selected. */
  emptyHint?: string
  /** Confirm button text; the selection count is appended. */
  actionLabel?: string
  /** Tooltip verb of an unselected tile ("Put in Sword", "Give Sword"). */
  tileVerb?: string
  /** Replace the hint with the container capacity text when maxSelect is set. */
  capacityHint?: boolean
  /** Exactly one piece is offered (recruiting), also from a stack. */
  singlePiece?: boolean
}>(), {
  excludeId: '',
  maxSelect: null,
  hint: 'Select the items to put inside.',
  emptyHint: 'You carry nothing you could put inside.',
  actionLabel: 'Put In',
  tileVerb: 'Put in',
  capacityHint: true,
  singlePiece: false,
})

const emit = defineEmits<{
  confirm: [itemIds: string[]]
  cancel: []
  itemHover: [item: any, event: MouseEvent]
  itemLeave: []
}>()

const selectedCounts = ref<Record<string, number>>({})
const activeGroupKey = ref<string | null>(null)

const itemId = (item: any): string => String(item?.id || '').trim()

const candidates = computed(() => {
  const excluded = props.excludeId.trim().toLowerCase()
  return (props.inventoryItems || []).filter((item: any) => itemId(item) && itemId(item).toLowerCase() !== excluded)
})

const groups = computed<InventoryGroup<any>[]>(() => groupInventoryItems(candidates.value))

const totalSelected = computed(() =>
  Object.values(selectedCounts.value).reduce((sum, count) => sum + count, 0),
)

/** Inventory entries of the selection: a stack fills one place, whatever its quantity. */
const selectedEntries = computed(() =>
  groups.value.reduce((sum, group) => sum + groupEntries(group, selectedCountFor(group)), 0),
)

const selectedCountFor = (group: InventoryGroup<any>): number => selectedCounts.value[group.key] ?? 0

const maxForGroup = (group: InventoryGroup<any>): number => {
  if (props.singlePiece) return 1
  if (props.maxSelect == null) return group.count
  const own = groupEntries(group, selectedCountFor(group))
  return groupLimit(group, Math.max(0, props.maxSelect - (selectedEntries.value - own)))
}

const activeGroup = computed<InventoryGroup<any> | null>(() => {
  if (!activeGroupKey.value) return null
  return groups.value.find((g) => g.key === activeGroupKey.value && g.count > 1) ?? null
})

const effectiveHint = computed(() => {
  if (props.capacityHint && props.maxSelect != null && props.maxSelect > 0) {
    return props.maxSelect === 1
      ? 'Select 1 item to put inside.'
      : `Select up to ${props.maxSelect} items to put inside.`
  }
  return props.hint
})

function setGroupCount(group: InventoryGroup<any>, nextCount: number): void {
  const clamped = Math.max(0, Math.min(nextCount, maxForGroup(group)))
  const next = { ...selectedCounts.value }
  if (clamped === 0) {
    delete next[group.key]
  } else {
    next[group.key] = clamped
  }
  selectedCounts.value = next
}

const toggle = (group: InventoryGroup<any>) => {
  if (props.busy) return
  const current = selectedCountFor(group)
  const fillsTheLastPlace = props.maxSelect === 1 && groupEntries(group, group.count) > 1
  if (group.count === 1 || props.singlePiece || fillsTheLastPlace) {
    if (current > 0) {
      setGroupCount(group, 0)
      return
    }
    if (props.maxSelect === 1 && selectedEntries.value >= 1) {
      selectedCounts.value = { [group.key]: 1 }
      return
    }
    setGroupCount(group, 1)
    return
  }
  activeGroupKey.value = group.key
  if (current === 0) {
    setGroupCount(group, 1)
  } else if (activeGroupKey.value === group.key && current >= maxForGroup(group)) {
    setGroupCount(group, 0)
  } else {
    setGroupCount(group, current + 1)
  }
}

const selectedIds = computed<string[]>(() =>
  groups.value.flatMap((group) => groupReferences(group, selectedCountFor(group))),
)

const confirm = () => {
  if (props.busy || !selectedIds.value.length) return
  emit('itemLeave')
  emit('confirm', selectedIds.value)
}

onBeforeUnmount(() => {
  emit('itemLeave')
})
</script>

<template>
  <template v-if="groups.length">
    <p class="tw-prompt-hint">{{ effectiveHint }}</p>
    <div class="grid grid-cols-4 sm:grid-cols-6 gap-2 max-h-56 overflow-y-auto p-0.5">
      <PromptItemTile
        v-for="group in groups"
        :key="group.key"
        :item="group.item"
        :selected="selectedCountFor(group) > 0"
        :disabled="busy || (selectedCountFor(group) === 0 && maxForGroup(group) === 0)"
        :title="selectedCountFor(group) > 0 ? `Selected ${selectedCountFor(group)} of ${group.count}` : `${tileVerb} ${group.item.name || group.item.id}`"
        @click="toggle(group)"
        @mouseenter="emit('itemHover', { ...group.item, entity_type: 'ITEM' }, $event)"
        @mouseleave="emit('itemLeave')"
      >
        <span
          v-if="group.count > 1"
          class="absolute top-1 left-1 px-1 rounded bg-slate-950/90 text-slate-100 border border-white/25 text-[9px] font-mono font-bold leading-tight"
        >
          {{ selectedCountFor(group) > 0 ? `${selectedCountFor(group)}/${group.count}` : `×${group.count}` }}
        </span>
        <span v-if="selectedCountFor(group) > 0" class="tw-prompt-tile-check"><Check class="w-3 h-3" stroke-width="3" /></span>
      </PromptItemTile>
    </div>

    <div
      v-if="activeGroup && !props.singlePiece && maxForGroup(activeGroup) > 1"
      class="mt-2 flex items-center justify-between gap-2 rounded-lg border border-white/10 bg-black/25 px-3 py-1.5 text-xs"
    >
      <span class="truncate font-semibold text-slate-200">
        {{ activeGroup.item.name || activeGroup.item.id }} ({{ selectedCountFor(activeGroup) }}/{{ activeGroup.count }})
      </span>
      <div class="flex items-center gap-1.5 shrink-0">
        <button
          type="button"
          class="tw-prompt-action tw-prompt-action--ghost !px-2 !py-1"
          :disabled="busy || selectedCountFor(activeGroup) <= 0"
          aria-label="Decrease quantity"
          @click="setGroupCount(activeGroup, selectedCountFor(activeGroup) - 1)"
        >
          <Minus class="w-3.5 h-3.5" />
        </button>
        <button
          type="button"
          class="tw-prompt-action tw-prompt-action--ghost !px-2 !py-1"
          :disabled="busy || selectedCountFor(activeGroup) >= maxForGroup(activeGroup)"
          aria-label="Increase quantity"
          @click="setGroupCount(activeGroup, selectedCountFor(activeGroup) + 1)"
        >
          <Plus class="w-3.5 h-3.5" />
        </button>
        <button
          type="button"
          class="tw-prompt-action tw-prompt-action--ghost !px-2 !py-1 text-[11px]"
          :disabled="busy || maxForGroup(activeGroup) === 0"
          @click="setGroupCount(activeGroup, maxForGroup(activeGroup))"
        >
          All ({{ maxForGroup(activeGroup) }})
        </button>
      </div>
    </div>
  </template>
  <p v-else class="tw-prompt-hint">{{ emptyHint }}</p>
  <div class="flex flex-wrap justify-end gap-2">
    <button type="button" class="tw-prompt-action tw-prompt-action--ghost" :disabled="busy" @click="emit('cancel')">
      <span>Back</span>
    </button>
    <button type="button" class="tw-prompt-action" :disabled="busy || !selectedIds.length" @click="confirm">
      <slot name="action-icon"><PackagePlus class="w-4 h-4" /></slot>
      <span>{{ totalSelected ? `${actionLabel} (${totalSelected})` : actionLabel }}</span>
    </button>
  </div>
</template>
