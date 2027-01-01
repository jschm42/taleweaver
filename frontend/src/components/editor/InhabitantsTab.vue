<script setup lang="ts">
/**
 * InhabitantsTab — the adventure's NPCs, one section per scene (in the editor's scene
 * order); NPCs without a known scene come last. Companions (NPCs with a `companion`
 * block) get a sky-blue ring and a COMPANION / IN PARTY badge. Pool NPCs (templates for
 * copies) have a section of their own. Search, type and party filter,
 * three tile sizes and a table view (`characters/`), like the Items page.
 */
import { computed } from 'vue'
import { Copy, Download, FileDown, ImagePlus, MapPin, Pencil, Plus, RefreshCw, Swords, Upload, UserPlus, UsersRound, Wand2 } from 'lucide-vue-next'
import { SIZE_OPTIONS, useListState, VIEW_OPTIONS, type TileSize } from '@/composables/editor/useListState'
import { hasAnyScript } from '@/utils/editor_utils'
import { sectionsOf } from '@/services/sectionService'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import type { MenuItem } from '@/components/ui/UiMenu.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import CharacterTable from '@/components/editor/characters/CharacterTable.vue'
import CharacterTile from '@/components/editor/characters/CharacterTile.vue'
import { characterTypeOptions, isCompanion, matchesCharacter, partyOptions, startsInParty } from '@/components/editor/characters/characterList'
import PlaceFilterBar from '@/components/editor/filters/PlaceFilterBar.vue'
import { isPoolNpc } from '@/components/editor/entity/poolNpc'
import { ELSEWHERE, sectionMapOf, usePlaceFilter } from '@/components/editor/filters/placeFilter'

const props = defineProps<{
  form: any
  adventure: any
  debugData: any
  isBatchGenerating: Record<string, boolean>
  isQuickGenerating: Record<string, boolean>
  editorNpcs: any[]
  ruleEnforcementMode: string
  visualsCacheVersion: number
  editorScenes?: any[]
  adventureScripts?: any[]
}>()

const hasScript = (npc: any): boolean =>
  hasAnyScript(npc, props.adventureScripts || props.adventure?.scripts || props.debugData?.adventure?.scripts)

const emit = defineEmits<{
  (e: 'quick-regen', kind: string, id: string): void
  (e: 'regen-all', kind: string, missingOnly?: boolean): void
  (e: 'open-regen-dialog', kind: string, id: string, label: string): void
  (e: 'open-upload-picker', kind: string, id: string, label: string): void
  (e: 'download-asset', path: string, label: string): void
  (e: 'open-text-edit', ...args: any[]): void
  (e: 'handle-hover', entity: any, event: MouseEvent): void
  (e: 'clear-hover'): void
  (e: 'request-move-npc-to-scene', npcId: string, name: string, currentSceneId: string): void
  (e: 'open-create-npc'): void
  (e: 'open-special-attacks', npc: any): void
  (e: 'export-entity', kind: 'npc', id: string, label: string): void
  (e: 'duplicate-entity', kind: 'npc', id: string): void
  (e: 'copy-to-library', npcId: string): void
  (e: 'import-entity', kind: 'npc'): void
}>()

function buildVisualImageUrl(imagePath?: string | null): string {
  if (!imagePath) return ''
  return `${imagePath}?v=${props.visualsCacheVersion}`
}

type InhabitantSection = { key: string; label: string; sceneId: string | null; npcs: any[] }

const POOL_KEY = '__POOL__'

const sceneKey = (sceneId?: string | null): string => String(sceneId || '').trim().toUpperCase()

/** One section per scene that has inhabitants, then everyone without a known scene. */
const sections = computed<InhabitantSection[]>(() => {
  const byScene = new Map<string, any[]>()
  for (const npc of props.editorNpcs) {
    const key = sceneKey(npc.current_scene_id)
    byScene.set(key, [...(byScene.get(key) ?? []), npc])
  }
  const result: InhabitantSection[] = []
  for (const scene of props.editorScenes ?? []) {
    const key = sceneKey(scene.id)
    const npcs = byScene.get(key)
    if (!npcs?.length) continue
    result.push({ key, label: scene.name || scene.label || scene.id, sceneId: scene.id, npcs })
    byScene.delete(key)
  }
  const rest = [...byScene.values()].flat()
  if (rest.length) result.push({ key: ELSEWHERE, label: 'Unassigned / elsewhere', sceneId: null, npcs: rest })
  return result
})

const adventureId = String(props.adventure?.id || props.debugData?.adventure?.id || '')
const placeFilter = usePlaceFilter({
  memoryKey: () => `characters:${adventureId}`,
  sections: () => sectionsOf(props.debugData?.adventure),
  sectionOfScene: () => sectionMapOf(props.editorScenes),
  groups: () => sections.value.map((s) => ({ sceneId: s.sceneId, label: s.label, count: s.npcs.length })),
})

const { search, filters, view, size, clear } = useListState('characters', adventureId, ['type', 'party'])
const typeOptions = computed(() => characterTypeOptions(props.editorNpcs))
// A remembered type whose last character is gone counts as "all types".
const activeType = computed(() => (typeOptions.value.some((o) => o.value === filters.type) ? filters.type : ''))
const isSearching = computed(() => Boolean(search.value.trim() || activeType.value || filters.party))

const matchingSections = computed<InhabitantSection[]>(() =>
  sections.value
    .filter((s) => placeFilter.matches(s.sceneId))
    .map((s) => ({ ...s, npcs: s.npcs.filter((npc) => matchesCharacter(npc, search.value.trim(), activeType.value, filters.party)) })),
)
/** Pool NPCs stand in no scene: they leave their scene's section for one at the end. */
const visibleSections = computed<InhabitantSection[]>(() => {
  const inScenes = matchingSections.value.map((s) => ({ ...s, npcs: s.npcs.filter((npc) => !isPoolNpc(npc)) }))
  const pool = matchingSections.value.flatMap((s) => s.npcs.filter(isPoolNpc))
  return [...inScenes, { key: POOL_KEY, label: 'NPC pool', sceneId: null, npcs: pool }].filter((s) => s.npcs.length)
})
const visibleNpcs = computed(() => visibleSections.value.flatMap((s) => s.npcs))
const showStats = computed(() => props.ruleEnforcementMode !== 'chat')

const GRID: Record<TileSize, string> = {
  sm: 'grid-cols-3 md:grid-cols-4 lg:grid-cols-6 xl:grid-cols-8',
  md: 'grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6',
  lg: 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4',
}

function marksOf(npc: any): string[] {
  return [
    ...(isCompanion(npc) ? [startsInParty(npc) ? 'In party' : 'Companion'] : []),
    ...(isPoolNpc(npc) ? ['Pool'] : npc.is_hidden ? ['Hidden'] : []),
    ...(showStats.value && npc.is_killable === false ? ['Immortal'] : []),
    ...(hasScript(npc) ? ['Scripts'] : []),
  ]
}

function openDetails(npc: any): void {
  emit('open-text-edit', 'npc', npc.id, npc.name, npc.description, '', npc.hp, npc.stamina, npc.mana, npc.goal, npc.character, npc.is_killable)
}

function menuOf(npc: any): MenuItem[] {
  const image = npc.image_url
  return [
    { label: 'Edit details', icon: Pencil, onSelect: () => openDetails(npc) },
    ...(showStats.value ? [{ label: 'Combat and specials', icon: Swords, onSelect: () => emit('open-special-attacks', npc) }] : []),
    { label: 'Move to scene', icon: MapPin, onSelect: () => emit('request-move-npc-to-scene', npc.id, npc.name, npc.current_scene_id || '') },
    { label: 'Duplicate', icon: Copy, onSelect: () => emit('duplicate-entity', 'npc', npc.id) },
    { label: 'Copy to My characters', icon: UserPlus, onSelect: () => emit('copy-to-library', npc.id) },
    { label: 'Export (.twe)', icon: FileDown, onSelect: () => emit('export-entity', 'npc', npc.id, npc.name) },
    { label: 'Regenerate image', icon: RefreshCw, tone: 'ai', separated: true, onSelect: () => emit('quick-regen', 'npc', npc.id) },
    { label: 'Regenerate with prompt', icon: Wand2, tone: 'ai', onSelect: () => emit('open-regen-dialog', 'npc', npc.id, npc.name) },
    { label: 'Upload image', icon: Upload, onSelect: () => emit('open-upload-picker', 'npc', npc.id, npc.name) },
    ...(image ? [{ label: 'Download image', icon: Download, onSelect: () => emit('download-asset', image, `${npc.name || 'npc'}_image`) }] : []),
  ]
}

function showHover(npc: any, event: MouseEvent): void {
  const { id, name, description, image_url, stats, inventory } = npc
  emit('handle-hover', { id, name, description, image_url, type: 'NPC', stats, inventory }, event)
}

function getSceneLabel(sceneId: string | null | undefined): string {
  if (!sceneId) return 'Unassigned'
  const match = props.editorScenes?.find((s: any) => String(s.id).toUpperCase() === String(sceneId).toUpperCase())
  return match?.name || match?.label || sceneId
}
</script>

<template>
  <div class="space-y-6 animate-page-in">
    <UiEmptyState v-if="!editorNpcs.length" :icon="UsersRound" title="No characters yet" description="Create an NPC to bring your scenes to life.">
      <template #action>
        <div class="flex flex-wrap justify-center gap-2">
          <UiButton variant="primary" :icon="Plus" @click="emit('open-create-npc')">Create NPC</UiButton>
          <UiButton :icon="Upload" @click="emit('import-entity', 'npc')">Import NPC</UiButton>
        </div>
      </template>
    </UiEmptyState>

    <template v-else>
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap gap-2">
          <UiButton variant="ai" size="sm" :icon="ImagePlus" :loading="!!isBatchGenerating['npc']" @click="emit('regen-all', 'npc', true)">Generate missing</UiButton>
          <UiButton variant="ai" size="sm" :icon="RefreshCw" :disabled="!!isBatchGenerating['npc']" @click="emit('regen-all', 'npc', false)">Regenerate all</UiButton>
        </div>
        <div class="flex flex-wrap items-center gap-3">
          <UiSegmented v-if="view === 'tiles'" v-model="size" :options="SIZE_OPTIONS" label="Tile size" />
          <UiSegmented v-model="view" :options="VIEW_OPTIONS" label="View" />
          <UiButton size="sm" :icon="Upload" @click="emit('import-entity', 'npc')">Import NPC</UiButton>
          <UiButton variant="primary" size="sm" :icon="Plus" @click="emit('open-create-npc')">Create NPC</UiButton>
        </div>
      </div>

      <PlaceFilterBar :filter="placeFilter" :shown="visibleNpcs.length" :total="editorNpcs.length" noun="characters" :extra-active="isSearching" @clear="clear">
        <UiField label="Search" class="w-full sm:w-64">
          <UiInput v-model="search" type="search" size="sm" placeholder="ID, name, role or type" />
        </UiField>
        <UiField label="Type" class="w-full sm:w-48">
          <UiSelect :model-value="activeType" :options="typeOptions" size="sm" @update:model-value="filters.type = String($event ?? '')" />
        </UiField>
        <UiField label="Party" class="w-full sm:w-48">
          <UiSelect v-model="filters.party" :options="partyOptions(editorNpcs)" size="sm" />
        </UiField>
      </PlaceFilterBar>

      <UiEmptyState
        v-if="!visibleNpcs.length"
        title="No characters found"
        description="No character matches the search and filters. Change or clear them."
      />
      <CharacterTable
        v-else-if="view === 'table'"
        :npcs="visibleNpcs"
        :scene-name="getSceneLabel"
        :image-url="buildVisualImageUrl"
        :marks-of="marksOf"
        :menu-of="menuOf"
        :is-generating="(id) => !!isQuickGenerating['npc_' + id]"
        :show-hp="showStats"
        @open="openDetails"
      />
      <section v-for="section in visibleSections" v-else :key="section.key" class="space-y-3">
        <h3 class="wb-subheading flex items-center gap-2 border-b border-wb-line pb-2">
          <component :is="section.key === POOL_KEY ? UsersRound : MapPin" class="h-4 w-4 text-wb-muted" aria-hidden="true" />
          {{ section.label }}
          <span v-if="section.sceneId" class="wb-mono text-wb-muted">{{ section.sceneId }}</span>
          <span class="tabular-nums text-wb-muted">({{ section.npcs.length }})</span>
        </h3>
        <p v-if="section.key === POOL_KEY" class="wb-body text-wb-muted">Templates that never appear themselves. Scene spawners and scripts put copies of them into scenes.</p>
        <div :class="['grid gap-4', GRID[size]]">
          <CharacterTile
            v-for="npc in section.npcs"
            :key="npc.id"
            :npc="npc"
            :size="size"
            :menu="menuOf(npc)"
            :has-script="hasScript(npc)"
            :is-generating="!!isQuickGenerating['npc_' + npc.id]"
            :show-stats="showStats"
            :scene-label="!section.sceneId && npc.current_scene_id ? getSceneLabel(npc.current_scene_id) : undefined"
            :image-url="buildVisualImageUrl"
            @open="openDetails(npc)"
            @hover="showHover(npc, $event)"
            @leave="emit('clear-hover')"
          />
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.animate-page-in { animation: pageIn 0.6s cubic-bezier(0.16,1,0.3,1) forwards; }
@keyframes pageIn { from { opacity: 0; transform: translateY(20px) scale(0.98); } to { opacity: 1; transform: translateY(0) scale(1); } }
</style>
