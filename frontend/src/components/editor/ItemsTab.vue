<script setup lang="ts">
import { computed } from 'vue'
import { Upload } from 'lucide-vue-next'
import { useItemHolders } from '@/composables/editor/useItemHolders'
import { SIZE_OPTIONS, useListState, VIEW_OPTIONS } from '@/composables/editor/useListState'
import { hasAnyScript } from '@/utils/editor_utils'
import type { WorldSection } from '@/services/sectionService'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import PlaceFilterBar from '@/components/editor/filters/PlaceFilterBar.vue'
import { groupsByScene, placeKey, sectionMapOf, usePlaceFilter } from '@/components/editor/filters/placeFilter'
import { itemTagOptions, itemTagsOf, itemTypeOptions, matchesItem } from '@/components/editor/items/itemList'
import { holderFilterOptions, isHeldBy } from '@/components/editor/items/itemHolders'
import ItemTable from '@/components/editor/items/ItemTable.vue'
import ItemTileSection from '@/components/editor/items/ItemTileSection.vue'
import ItemTile from './ItemTile.vue'

interface SceneOption {
  id: string
  name: string
  label?: string
  section_id?: string | null
  imageUrl?: string | null
  type?: string
}

const props = defineProps<{
  editorObjects: any[]
  editorSwitches: any[]
  editorContainers: any[]
  editorTextLogs: any[]
  /** CONSTRUCTABLE meta items: never in the world, no image, not filtered by scene. */
  editorConstructables?: any[]
  isBatchGenerating: Record<string, boolean>
  isQuickGenerating: Record<string, boolean>
  activeMenuId: string | null
  ruleEnforcementMode: string
  visualsCacheVersion: number
  editorScenes?: SceneOption[]
  adventureId?: string
  worldSections?: WorldSection[]
  adventureScripts?: any[]
}>()

const hasScript = (obj: any): boolean => hasAnyScript(obj, props.adventureScripts)

const emit = defineEmits<{
  (e: 'quick-regen', kind: string, id: string): void
  (e: 'regen-all', kind: string, missingOnly?: boolean): void
  (e: 'open-regen-dialog', kind: string, id: string, label: string): void
  (e: 'open-upload-picker', kind: string, id: string, label: string): void
  (e: 'download-asset', path: string, label: string): void
  (e: 'open-text-edit', ...args: any[]): void
  (e: 'toggle-menu', id: string, event: MouseEvent): void
  (e: 'handle-hover', entity: any, event: MouseEvent): void
  (e: 'clear-hover'): void
  (e: 'request-change-item-type', itemId: string, name: string, currentItemType: string): void
  (e: 'request-move-item-to-scene', itemId: string, name: string, currentSceneId: string): void
  (e: 'request-delete-item', itemId: string, name: string): void
  (e: 'export-entity', kind: 'item', id: string, label: string): void
  (e: 'duplicate-entity', kind: 'item', id: string): void
  (e: 'import-entity', kind: 'item'): void
}>()

const isContainerLocked = (obj: any): boolean => {
  if (!['CONTAINER', 'CONTAINER_SWITCH'].includes(String(obj?.item_type || '').toUpperCase())) return false
  if (typeof obj?.locked === 'boolean') return obj.locked
  const metadata = (obj?.metadata_json && typeof obj.metadata_json === 'object') ? obj.metadata_json : {}
  return Boolean(metadata.code_to_unlock || metadata.item_to_unlock)
}

const isItemLocked = (obj: any): boolean => {
  if (['CONTAINER', 'CONTAINER_SWITCH', 'SWITCH', 'CONSTRUCTABLE'].includes(String(obj?.item_type || '').toUpperCase())) {
    return false
  }
  return Boolean(obj?.locked === true || obj?.metadata_json?.locked === true)
}

const containerBadges = (obj: any) => {
  const badges: Array<{ label: string; class: string }> = []
  if (String(obj?.item_type || '').toUpperCase() === 'CONTAINER_SWITCH') {
    badges.push(...SWITCH_BADGE)
  }
  if (isContainerLocked(obj)) {
    badges.push(...LOCKED_BADGE)
  }
  return badges
}

const objectBadges = (obj: any) => {
  const badges: Array<{ label: string; class: string }> = []
  if (obj.is_hidden) badges.push(...HIDDEN_BADGE)
  if (isItemLocked(obj)) badges.push(...LOCKED_BADGE)
  return badges
}

function buildVisualImageUrl(imagePath?: string | null) {
  if (!imagePath) return ''
  return `${imagePath}?v=${props.visualsCacheVersion}`
}

/** Props every tile gets, whatever its section. */
const tileProps = (obj: any) => ({
  obj,
  hasScript: hasScript(obj),
  imageUrl: buildVisualImageUrl(obj.image_url),
  isGenerating: !!props.isQuickGenerating['object_' + obj.id],
  menuOpen: props.activeMenuId === obj.id,
})

/** Forwards every tile menu action unchanged to the editor view. */
const tileListeners = {
  'quick-regen': (kind: string, id: string) => emit('quick-regen', kind, id),
  'open-regen-dialog': (kind: string, id: string, label: string) => emit('open-regen-dialog', kind, id, label),
  'open-upload-picker': (kind: string, id: string, label: string) => emit('open-upload-picker', kind, id, label),
  'download-asset': (path: string, label: string) => emit('download-asset', path, label),
  'open-text-edit': (...args: any[]) => emit('open-text-edit', ...args),
  'toggle-menu': (id: string, event: MouseEvent) => emit('toggle-menu', id, event),
  'handle-hover': (entity: any, event: MouseEvent) => emit('handle-hover', entity, event),
  'clear-hover': () => emit('clear-hover'),
  'request-change-item-type': (id: string, name: string, type: string) => emit('request-change-item-type', id, name, type),
  'request-move-item-to-scene': (id: string, name: string, scene: string) => emit('request-move-item-to-scene', id, name, scene),
  'request-delete-item': (id: string, name: string) => emit('request-delete-item', id, name),
  'export-entity': (kind: 'item', id: string, label: string) => emit('export-entity', kind, id, label),
  'duplicate-entity': (kind: 'item', id: string) => emit('duplicate-entity', kind, id),
}

const LOG_BADGE = [{ label: 'LOG', class: 'border-cyan-500/40 bg-cyan-500/20 text-cyan-200' }]
const LOCKED_BADGE = [{ label: 'LOCKED', class: 'border-amber-400/50 bg-amber-500/25 text-amber-100' }]
const SWITCH_BADGE = [{ label: 'SWITCH', class: 'border-lime-400/50 bg-lime-500/25 text-lime-100' }]
const HIDDEN_BADGE = [{ label: 'HIDDEN', class: 'border-violet-500/50 bg-violet-500/30 text-violet-200' }]
const CONSTRUCTABLE_BADGE = [{ label: 'CONSTRUCTABLE', class: 'border-orange-400/50 bg-orange-500/25 text-orange-100' }]

const textLogHover = (obj: any) => ({
  id: obj.id,
  name: obj.name,
  description: obj.metadata_json?.text_log_content || obj.description,
  image_url: obj.image_url,
  type: 'TEXT_LOG',
  stats: {},
})

// Region and scene filter of the world items (constructables are never in a scene).
const worldItems = computed(() => [...props.editorTextLogs, ...props.editorContainers, ...props.editorSwitches, ...props.editorObjects])
const placeFilter = usePlaceFilter({
  memoryKey: () => `items:${props.adventureId || ''}`,
  sections: () => props.worldSections || [],
  sectionOfScene: () => sectionMapOf(props.editorScenes),
  groups: () => groupsByScene(worldItems.value, props.editorScenes),
})

const { holders } = useItemHolders()
const { search, filters, view, size, clear: clearSearch } = useListState('items', props.adventureId || '', ['type', 'holder', 'tag'])

const allItems = computed(() => [...worldItems.value, ...(props.editorConstructables || [])])
const typeOptions = computed(() => itemTypeOptions(allItems.value))
// A remembered type whose last item is gone counts as "all types".
const activeType = computed(() => (typeOptions.value.some((o) => o.value === filters.type) ? filters.type : ''))
const tagOptions = computed(() => itemTagOptions(allItems.value))
// A remembered tag whose last item is gone counts as "all tags".
const activeTag = computed(() => (tagOptions.value.some((o) => o.value === filters.tag) ? filters.tag : ''))
const holderOptions = computed(() => holderFilterOptions(holders.value, worldItems.value.map((item) => String(item.id))))
const activeHolder = computed(() => (holderOptions.value.some((o) => o.value === filters.holder) ? filters.holder : ''))
const isSearching = computed(() => Boolean(search.value.trim() || activeType.value || activeTag.value || activeHolder.value))
const sceneNames = computed(() => new Map((props.editorScenes || []).map((s) => [placeKey(s.id), s.name || s.label || s.id])))

function sceneName(sceneId: string | null | undefined): string {
  return sceneNames.value.get(placeKey(sceneId)) ?? 'Unassigned'
}

function inPlace(item: any): boolean {
  return placeFilter.matches(sceneNames.value.has(placeKey(item?.current_scene_id)) ? item.current_scene_id : null)
}

/** Recipes are never in the world, so a holder filter hides them. */
function passesPlaceAndHolder(item: any, inWorld: boolean): boolean {
  if (!inWorld) return !activeHolder.value
  return inPlace(item) && isHeldBy(holders.value.get(String(item.id)), activeHolder.value)
}

interface ItemGroup {
  /** Batch image kind of the editor. */
  kind: string
  title: string
  items: any[]
  shown: any[]
  accentClass: string
  inWorld: boolean
  badges: (obj: any) => Array<{ label: string; class: string }>
}

function group(kind: string, title: string, items: any[], accentClass: string, badges: ItemGroup['badges']): ItemGroup {
  const inWorld = kind !== 'constructable'
  const shown = items.filter((item) => matchesItem(item, search.value.trim(), activeType.value, activeTag.value) && passesPlaceAndHolder(item, inWorld))
  return { kind, title, items, shown, accentClass, inWorld, badges }
}

const groups = computed(() => [
  group('text-log', 'Text logs', props.editorTextLogs, 'border-cyan-500/20', () => LOG_BADGE),
  group('container', 'Containers', props.editorContainers, 'border-amber-500/20', containerBadges),
  group('switch', 'Switches', props.editorSwitches, 'border-lime-500/20', () => SWITCH_BADGE),
  group('object', 'Mystical objects', props.editorObjects, 'border-white/5', objectBadges),
  group('constructable', 'Constructables', props.editorConstructables || [], 'border-orange-500/20', () => CONSTRUCTABLE_BADGE),
])
const shownItems = computed(() => groups.value.flatMap((g) => g.shown))

function marksOf(obj: any): string[] {
  return [
    ...(obj.is_hidden && obj.item_type !== 'CONSTRUCTABLE' ? ['Hidden'] : []),
    ...(isContainerLocked(obj) || isItemLocked(obj) ? ['Locked'] : []),
    ...(hasScript(obj) ? ['Scripts'] : []),
    ...itemTagsOf(obj).map((tag) => `#${tag}`),
  ]
}

function showsStatsDot(kind: string, obj: any): boolean {
  return kind === 'object' && props.ruleEnforcementMode !== 'chat' && Object.keys(obj.stats || {}).length > 0
}
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center justify-end gap-3">
      <template v-if="allItems.length">
        <UiSegmented v-if="view === 'tiles'" v-model="size" :options="SIZE_OPTIONS" label="Tile size" />
        <UiSegmented v-model="view" :options="VIEW_OPTIONS" label="View" />
      </template>
      <UiButton size="sm" :icon="Upload" @click="emit('import-entity', 'item')">Import item</UiButton>
    </div>
    <section v-if="allItems.length" class="space-y-8 animate-page-in">
      <PlaceFilterBar :filter="placeFilter" :shown="shownItems.length" :total="allItems.length" noun="items" :extra-active="isSearching" @clear="clearSearch">
        <UiField label="Search" class="w-full sm:w-64">
          <UiInput v-model="search" type="search" size="sm" placeholder="ID, name, type or tag" />
        </UiField>
        <UiField label="Type" class="w-full sm:w-48">
          <UiSelect :model-value="activeType" :options="typeOptions" size="sm" @update:model-value="filters.type = String($event ?? '')" />
        </UiField>
        <UiField v-if="tagOptions.length > 1" label="Tag" class="w-full sm:w-44">
          <UiSelect :model-value="activeTag" :options="tagOptions" size="sm" @update:model-value="filters.tag = String($event ?? '')" />
        </UiField>
        <UiField label="Held by" class="w-full sm:w-64">
          <UiSelect :model-value="activeHolder" :options="holderOptions" size="sm" @update:model-value="filters.holder = String($event ?? '')" />
        </UiField>
      </PlaceFilterBar>

      <UiEmptyState
        v-if="!shownItems.length"
        title="No items found"
        description="No item matches the search and filters. Change or clear them."
      />
      <ItemTable
        v-else-if="view === 'table'"
        :items="shownItems"
        :scene-name="sceneName"
        :image-url="buildVisualImageUrl"
        :marks-of="marksOf"
        :is-generating="(id) => !!isQuickGenerating['object_' + id]"
        v-on="tileListeners"
      />
      <template v-for="g in groups" v-else :key="g.kind">
        <ItemTileSection
          v-if="g.shown.length"
          :title="g.title"
          :shown="g.shown.length"
          :total="g.items.length"
          :size="size"
          :image-actions="g.inWorld"
          :is-generating="!!isBatchGenerating[g.kind]"
          hint="Never appear in the world, no image."
          @generate="(missingOnly) => emit('regen-all', g.kind, missingOnly)"
        >
          <ItemTile
            v-for="obj in g.shown"
            :key="obj.id"
            v-bind="tileProps(obj)"
            :size="size"
            :accent-class="g.accentClass"
            :menu-hover-class="g.kind === 'text-log' ? 'hover:bg-cyan-500' : undefined"
            :badges="g.badges(obj)"
            :hover-entity="g.kind === 'text-log' ? textLogHover(obj) : undefined"
            :show-stats-dot="showsStatsDot(g.kind, obj)"
            :image-actions="g.inWorld"
            :movable="g.inWorld"
            v-on="tileListeners"
          />
        </ItemTileSection>
      </template>
    </section>
  </div>
</template>

<style scoped>
.animate-page-in { animation: pageIn 0.6s cubic-bezier(0.16,1,0.3,1) forwards; }
@keyframes pageIn { from { opacity: 0; transform: translateY(20px) scale(0.98); } to { opacity: 1; transform: translateY(0) scale(1); } }
</style>
