<script setup lang="ts">
/**
 * ScenesTab — the adventure's scenes, one section per region when there are several. Search,
 * property and region filter, three tile sizes and a table view (`scenes/`), like the Items and
 * Characters pages. Rooms generated in play are listed below for information.
 */
import { computed } from 'vue'
import { Download, ImagePlus, Map as MapIcon, MapPin, Pencil, Plus, RefreshCw, Star, Upload, Wand2 } from 'lucide-vue-next'
import { SIZE_OPTIONS, useListState, VIEW_OPTIONS, type TileSize } from '@/composables/editor/useListState'
import { hasRenderableImagePath } from '@/utils/game_icons'
import { hasAnyScript } from '@/utils/editor_utils'
import { sectionsOf } from '@/services/sectionService'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import type { MenuItem } from '@/components/ui/UiMenu.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import PlaceFilterBar from '@/components/editor/filters/PlaceFilterBar.vue'
import { sectionMapOf, usePlaceFilter } from '@/components/editor/filters/placeFilter'
import DynamicSceneCard from '@/components/editor/scenes/DynamicSceneCard.vue'
import SceneTable from '@/components/editor/scenes/SceneTable.vue'
import SceneTile from '@/components/editor/scenes/SceneTile.vue'
import {
  countByScene, countExits, dynamicScenes, isActiveZone, matchesScene, matchesWords, propertyOptions, sceneKey, sceneTitle, type SceneFacts,
} from '@/components/editor/scenes/sceneList'

const props = defineProps<{
  editorScenes: any[]
  debugData?: any
  isBatchGenerating: Record<string, boolean>
  isQuickGenerating: Record<string, boolean>
  visualsCacheVersion: number
  isSettingStartScene?: boolean
  adventureId?: string
  adventureScripts?: any[]
}>()

const emit = defineEmits<{
  (e: 'open-scene', sceneId: string): void
  (e: 'regen-all', kind: string, missingOnly?: boolean): void
  (e: 'quick-regen', kind: string, id: string): void
  (e: 'open-regen-dialog', kind: string, id: string, label: string): void
  (e: 'open-upload-picker', kind: string, id: string, label: string): void
  (e: 'download-asset', path: string, label: string): void
  (e: 'handle-hover', entity: any, event: MouseEvent): void
  (e: 'clear-hover'): void
  (e: 'set-start-scene', sceneId: string): void
  (e: 'create-new-scene'): void
}>()

const exits = computed<any[]>(() => props.debugData?.exits ?? [])
const exitCounts = computed(() => countExits(exits.value))
const characterCounts = computed(() => countByScene(props.debugData?.npcs ?? []))
// Recipes (CONSTRUCTABLE) are never in the world, whatever scene they name.
const itemCounts = computed(() =>
  countByScene((props.debugData?.objects ?? []).filter((item: any) => String(item?.item_type).toUpperCase() !== 'CONSTRUCTABLE')),
)

function factsOf(scene: any): SceneFacts {
  const key = sceneKey(scene.id)
  return {
    exits: exitCounts.value.get(key) ?? 0,
    characters: characterCounts.value.get(key) ?? 0,
    items: itemCounts.value.get(key) ?? 0,
    hasImage: hasRenderableImagePath(scene.image_url),
    hasScript: hasAnyScript(scene, props.adventureScripts),
  }
}

const regions = computed(() => sectionsOf(props.debugData?.adventure))
const placeFilter = usePlaceFilter({
  memoryKey: () => `scenes:${props.adventureId || ''}`,
  sections: () => regions.value,
  sectionOfScene: () => sectionMapOf(props.editorScenes),
  groups: () => props.editorScenes.map((scene) => ({ sceneId: String(scene.id), label: sceneTitle(scene), count: 1 })),
})

const { search, filters, view, size, clear } = useListState('scenes', props.adventureId || '', ['property'])
const properties = computed(() => propertyOptions(props.editorScenes, factsOf))
// A remembered property no scene has any more counts as "all scenes".
const activeProperty = computed(() => (properties.value.some((o) => o.value === filters.property) ? filters.property : ''))
const isSearching = computed(() => Boolean(search.value.trim() || activeProperty.value))

const visibleScenes = computed(() =>
  props.editorScenes.filter(
    (scene) => placeFilter.matches(scene.id) && matchesScene(scene, factsOf(scene), search.value.trim(), activeProperty.value),
  ),
)

const allDynamicScenes = computed(() => dynamicScenes(exits.value, sceneLabel))
/** Rooms that do not exist yet have none of the properties. */
const visibleDynamicScenes = computed(() =>
  activeProperty.value
    ? []
    : allDynamicScenes.value.filter(
        (room) =>
          placeFilter.matches(room.fromSceneId) &&
          matchesWords(`${room.fromSceneLabel} ${room.exitLabel} ${room.theme}`, search.value.trim()),
      ),
)

function sceneLabel(sceneId: string): string {
  const scene = props.editorScenes.find((entry) => sceneKey(entry.id) === sceneKey(sceneId))
  return scene ? sceneTitle(scene) : sceneId || 'Unknown scene'
}

function regionName(scene: any): string {
  const region = regions.value.find((entry) => entry.id === scene.section_id)
  return region?.label || region?.id || 'No region'
}

/** The shown scenes by region, in the order of the regions; one group without regions. */
const groups = computed<{ key: string; label: string; scenes: any[] }[]>(() => {
  if (!placeFilter.hasRegions.value) return [{ key: 'all', label: '', scenes: visibleScenes.value }]
  const known = new Set(regions.value.map((region) => region.id))
  return [
    ...regions.value.map((region) => ({
      key: region.id,
      label: region.label || region.id,
      scenes: visibleScenes.value.filter((scene) => scene.section_id === region.id),
    })),
    { key: '', label: 'No region', scenes: visibleScenes.value.filter((scene) => !known.has(scene.section_id)) },
  ].filter((group) => group.scenes.length)
})

const GRID: Record<TileSize, string> = {
  sm: 'grid-cols-2 sm:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6',
  md: 'grid-cols-1 sm:grid-cols-3 lg:grid-cols-4',
  lg: 'grid-cols-1 sm:grid-cols-2 xl:grid-cols-3',
}

const startSceneKey = computed(() => sceneKey(props.debugData?.adventure?.start_scene_id || props.editorScenes[0]?.id))
const isStart = (scene: any): boolean => sceneKey(scene.id) === startSceneKey.value

function marksOf(scene: any): string[] {
  return [
    ...(isActiveZone(scene.dynamic_zone) ? ['Dynamic zone'] : []),
    ...(scene.is_respawn_point ? ['Revival point'] : []),
    ...(scene.is_fast_travel_point ? ['Fast travel'] : []),
    ...(scene.audio_track_id ? ['Music'] : []),
    ...(factsOf(scene).hasScript ? ['Scripts'] : []),
  ]
}

function menuOf(scene: any): MenuItem[] {
  const { id, image_url: image } = scene
  const title = sceneTitle(scene)
  return [
    { label: 'Edit scene', icon: Pencil, onSelect: () => emit('open-scene', id) },
    { label: 'Set as start scene', icon: Star, disabled: isStart(scene) || props.isSettingStartScene, onSelect: () => emit('set-start-scene', id) },
    { label: 'Regenerate image', icon: RefreshCw, tone: 'ai', separated: true, onSelect: () => emit('quick-regen', 'scene', id) },
    { label: 'Regenerate with prompt', icon: Wand2, tone: 'ai', onSelect: () => emit('open-regen-dialog', 'scene', id, title) },
    { label: 'Upload image', icon: Upload, onSelect: () => emit('open-upload-picker', 'scene', id, title) },
    ...(image ? [{ label: 'Download image', icon: Download, onSelect: () => emit('download-asset', image, `${title}_image`) }] : []),
  ]
}

function showHover(scene: any, event: MouseEvent): void {
  const { id, description, image_url } = scene
  emit('handle-hover', { id, name: sceneTitle(scene), description, image_url, type: 'LOCATION' }, event)
}
</script>

<template>
  <div class="space-y-6">
    <UiEmptyState v-if="!editorScenes.length" :icon="MapIcon" title="No scenes yet" description="Create your first world location to get started.">
      <template #action>
        <UiButton variant="primary" :icon="Plus" @click="emit('create-new-scene')">New scene</UiButton>
      </template>
    </UiEmptyState>

    <template v-else>
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap gap-2">
          <UiButton variant="ai" size="sm" :icon="ImagePlus" :loading="!!isBatchGenerating['scene']" @click="emit('regen-all', 'scene', true)">Generate missing images</UiButton>
          <UiButton variant="ai" size="sm" :icon="RefreshCw" :disabled="!!isBatchGenerating['scene']" @click="emit('regen-all', 'scene', false)">Regenerate all images</UiButton>
        </div>
        <div class="flex flex-wrap items-center gap-3">
          <UiSegmented v-if="view === 'tiles'" v-model="size" :options="SIZE_OPTIONS" label="Tile size" />
          <UiSegmented v-model="view" :options="VIEW_OPTIONS" label="View" />
          <UiButton variant="primary" size="sm" :icon="Plus" @click="emit('create-new-scene')">New scene</UiButton>
        </div>
      </div>

      <PlaceFilterBar :filter="placeFilter" :shown="visibleScenes.length" :total="editorScenes.length" noun="scenes" :show-scene="false" :extra-active="isSearching" @clear="clear">
        <UiField label="Search" class="w-full sm:w-64">
          <UiInput v-model="search" type="search" size="sm" placeholder="ID or name" />
        </UiField>
        <UiField label="Property" class="w-full sm:w-64">
          <UiSelect :model-value="activeProperty" :options="properties" size="sm" @update:model-value="filters.property = String($event ?? '')" />
        </UiField>
      </PlaceFilterBar>

      <UiEmptyState
        v-if="!visibleScenes.length && !visibleDynamicScenes.length"
        title="No scenes found"
        description="No scene matches the search and filters. Change or clear them."
      />
      <SceneTable
        v-else-if="view === 'table' && visibleScenes.length"
        :scenes="visibleScenes"
        :facts-of="factsOf"
        :region-name="regionName"
        :show-region="placeFilter.hasRegions.value"
        :is-start="isStart"
        :marks-of="marksOf"
        :menu-of="menuOf"
        :is-generating="(id) => !!isQuickGenerating['scene_' + id]"
        :image-version="visualsCacheVersion"
        @open="emit('open-scene', $event.id)"
      />
      <section v-for="group in groups" v-else :key="group.key" class="space-y-3">
        <h3 v-if="group.label" class="wb-subheading flex items-center gap-2 border-b border-wb-line pb-2">
          <MapPin class="h-4 w-4 text-wb-muted" aria-hidden="true" />
          {{ group.label }}
          <span class="tabular-nums text-wb-muted">({{ group.scenes.length }})</span>
        </h3>
        <div :class="['grid gap-4', GRID[size]]">
          <SceneTile
            v-for="scene in group.scenes"
            :key="scene.id"
            :scene="scene"
            :size="size"
            :facts="factsOf(scene)"
            :is-start="isStart(scene)"
            :marks="marksOf(scene)"
            :menu="menuOf(scene)"
            :is-generating="!!isQuickGenerating['scene_' + scene.id]"
            :image-version="visualsCacheVersion"
            @open="emit('open-scene', scene.id)"
            @hover="showHover(scene, $event)"
            @leave="emit('clear-hover')"
          />
        </div>
      </section>

      <section v-if="visibleDynamicScenes.length" class="space-y-3">
        <div class="border-b border-wb-line pb-2">
          <h3 class="wb-subheading">Dynamic scenes <span class="tabular-nums text-wb-muted">({{ visibleDynamicScenes.length }})</span></h3>
          <p class="wb-hint">Generated in play when the player first enters them.</p>
        </div>
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <DynamicSceneCard v-for="room in visibleDynamicScenes" :key="room.key" :scene="room" />
        </div>
      </section>
    </template>
  </div>
</template>
