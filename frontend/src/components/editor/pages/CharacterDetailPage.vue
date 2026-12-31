<script setup lang="ts">
/**
 * Detail page of one character of the adventure (route adventure-editor-hero), one tab per part
 * (tab in `?panel=`): profile with AI generation, stats, equipment, inventory, combat and
 * triggers. The character is one draft saved through the save bar (`PUT .../editor/heroes`);
 * talents and combat actions also save with their own editors (which check their scripts), and
 * what they saved is taken into the draft. Spec: docs/specs/selectable_protagonists.md.
 */
import { computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, ChevronLeft, ChevronRight, Download, SearchX, Upload } from 'lucide-vue-next'
import { api } from '@/composables/useApi'
import { useEditor } from '@/composables/editor/editorContext'
import { useAssistantFormDraft, useAssistantPage } from '@/composables/editor/assistant/assistantPages'
import { useConfirm } from '@/composables/useDialogs'
import { useDraft } from '@/composables/useDraft'
import { useToast } from '@/composables/useToast'
import { useUnsavedGuard } from '@/composables/useUnsavedGuard'
import type { AdventureCharacter, CharacterGenerator } from '@/types/heroes'
import HeroPresetForm from '@/components/editor/protagonist/heroes/HeroPresetForm.vue'
import { castOf } from '@/components/editor/protagonist/heroes/heroCast'
import CharacterCombatPanel from '@/components/editor/protagonist/CharacterCombatPanel.vue'
import ProtagonistEquipmentPanel from '@/components/editor/protagonist/ProtagonistEquipmentPanel.vue'
import ProtagonistInventoryPanel from '@/components/editor/protagonist/ProtagonistInventoryPanel.vue'
import ProtagonistStatsPanel from '@/components/editor/protagonist/ProtagonistStatsPanel.vue'
import ProtagonistTriggersPanel from '@/components/editor/protagonist/ProtagonistTriggersPanel.vue'
import type { CreateItemTarget } from '@/components/editor/protagonist/protagonistTypes'
import type { ItemHolder } from '@/components/editor/items/itemHolders'
import NpcVoicePicker from '@/components/editor/NpcVoicePicker.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiIdTag from '@/components/ui/UiIdTag.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiSection from '@/components/ui/UiSection.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import UiTabs from '@/components/ui/UiTabs.vue'

type PanelId = 'general' | 'stats' | 'equipment' | 'inventory' | 'combat' | 'triggers'

const editor = useEditor()
const route = useRoute()
const router = useRouter()
const confirm = useConfirm()
const toast = useToast()

const heroId = computed(() => String(route.params.heroId ?? ''))
const cast = computed(() => castOf(editor.debugData?.adventure as Record<string, unknown> | undefined))
const position = computed(() => cast.value.characters.findIndex((c) => c.id === heroId.value))
const saved = computed<AdventureCharacter | null>(() => cast.value.characters[position.value] ?? null)
const hasRules = computed(() => editor.form.rule_enforcement_mode !== 'chat')

const { draft, isDirty, changedCount, isSaving, reset, commit } = useDraft<AdventureCharacter | null>(() => saved.value)
useUnsavedGuard(isDirty)
useAssistantPage(() => ({
  page: 'hero',
  label: `Playable character: ${draft.value?.name || heroId.value}`,
  targetType: 'protagonist',
  targetId: heroId.value,
}))
useAssistantFormDraft({ kind: () => 'protagonist', draft: () => draft.value, saved: () => saved.value, survivesReload: true })

/** The combat editors saved: their lists are the stored ones now. */
watch(
  () => [saved.value?.talents, saved.value?.special_actions] as const,
  ([talents, actions]) => {
    if (!draft.value || !talents || !actions) return
    draft.value.talents = JSON.parse(JSON.stringify(talents))
    draft.value.special_actions = JSON.parse(JSON.stringify(actions))
  },
)

/** A portrait drawn or uploaded meanwhile is stored at once; the draft takes it over. */
watch(
  () => saved.value?.profile_image,
  (image) => {
    if (draft.value && image !== undefined) draft.value.profile_image = image
  },
)

const tabs = computed(() => [
  { id: 'general' as const, label: 'General' },
  ...(hasRules.value
    ? [
        { id: 'stats' as const, label: 'Stats' },
        { id: 'equipment' as const, label: 'Equipment' },
        { id: 'inventory' as const, label: 'Inventory', count: draft.value?.starting_inventory.length ?? null },
        { id: 'combat' as const, label: 'Combat' },
      ]
    : []),
  { id: 'triggers' as const, label: 'Triggers' },
])

const panel = computed<PanelId>({
  get: () => tabs.value.find((tab) => tab.id === route.query.panel)?.id ?? 'general',
  set: (value) => {
    void router.replace({ query: { ...route.query, panel: value === 'general' ? undefined : value } })
  },
})

/** AI sheets for this adventure; its known tags and (switchable) setting shape them. */
const heroGenerator = computed<CharacterGenerator>(() => ({
  withSetting: true,
  parts: hasRules.value ? ['profile', 'stats', 'items', 'combat'] : ['profile'],
  generate: (request) => api.generateHero(editor.adventureId, request),
  generateField: (request) => api.generateHeroField(editor.adventureId, request),
  suggest: (request) => api.suggestHeroIdea(editor.adventureId, request),
}))

function backToList(): void {
  void router.push({ name: 'adventure-editor', params: { adventureId: editor.adventureId }, query: { tab: 'protagonist' } })
}

function openSibling(step: number): void {
  const next = cast.value.characters[position.value + step]
  if (next) void router.push({ params: { heroId: next.id }, query: route.query })
}

function portraitAction(kind: 'draw' | 'upload'): void {
  const character = draft.value
  if (!character) return
  if (kind === 'draw') editor.openRegenerateDialog('protagonist', character.id, character.name)
  else editor.openUploadPicker('protagonist', character.id, character.name)
}

const holder = computed<ItemHolder>(() => ({ kind: 'character', id: heroId.value, name: draft.value?.name || heroId.value }))
const assignedIds = computed(() => [
  ...(draft.value?.starting_inventory ?? []),
  ...Object.values(draft.value?.starting_equipment ?? {}),
])

/** A new item goes into the slot or inventory row it was created for (saved with the draft). */
function createItem(target: CreateItemTarget): void {
  editor.createItemForCharacter(target, (itemId: string) => {
    const character = draft.value
    if (!character) return
    if (target.type === 'equipment' && target.key) {
      character.starting_equipment = { ...character.starting_equipment, [target.key]: itemId }
      return
    }
    const items = [...character.starting_inventory]
    if (target.index !== undefined && target.index < items.length) items[target.index] = itemId
    else items.push(itemId)
    character.starting_inventory = items
  })
}

async function save(): Promise<void> {
  if (!draft.value?.name.trim()) {
    toast.warn('The character needs a name.')
    return
  }
  try {
    await commit(async (value) => {
      const presets = cast.value.characters.map((c) => {
        if (c.id !== heroId.value || !value) return c
        return { ...value, starting_inventory: value.starting_inventory.filter(Boolean) }
      })
      await api.saveHeroCast(editor.adventureId, { presets })
      await editor.fetchDebugInfo()
    })
    toast.success('Character saved.')
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : 'Failed to save the character.')
  }
}

async function remove(): Promise<void> {
  const name = saved.value?.name || heroId.value
  const last = cast.value.characters.length === 1
  const ok = await confirm({
    title: `Delete ${name}?`,
    message: last
      ? 'This is the last character: without one the adventure cannot be started. Running sessions keep playing it.'
      : 'The character is removed from this adventure. Running sessions keep playing it.',
    confirmLabel: 'Delete character',
    danger: true,
  })
  if (!ok) return
  const { characters, selection } = cast.value
  const rest = characters.filter((c) => c.id !== heroId.value)
  const defaultId = selection.default_hero_id === heroId.value ? (rest[0]?.id ?? '') : selection.default_hero_id
  try {
    await api.saveHeroCast(editor.adventureId, { presets: rest, selection: { ...selection, default_hero_id: defaultId } })
    reset()
    await editor.fetchDebugInfo()
    toast.success('Character deleted.')
    backToList()
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : 'Failed to delete the character.')
  }
}
</script>

<template>
  <div class="space-y-4">
    <nav class="flex flex-wrap items-center justify-between gap-3" aria-label="Breadcrumb">
      <div class="flex min-w-0 items-center gap-2">
        <UiButton variant="ghost" size="sm" :icon="ArrowLeft" @click="backToList">Characters</UiButton>
        <span class="wb-hint" aria-hidden="true">/</span>
        <span class="wb-subheading truncate">{{ saved?.name || heroId }}</span>
        <UiIdTag :value="heroId" />
      </div>
      <div v-if="position >= 0" class="flex flex-wrap items-center gap-1">
        <UiButton size="sm" :icon="Upload" :disabled="isDirty" @click="editor.importEntity('protagonist', undefined, heroId)">Import</UiButton>
        <UiButton size="sm" :icon="Download" :disabled="isDirty" @click="editor.exportEntity('protagonist', heroId, saved?.name || heroId)">Export</UiButton>
        <span class="wb-hint ml-2 tabular-nums">{{ position + 1 }} / {{ cast.characters.length }}</span>
        <UiIconButton :icon="ChevronLeft" label="Previous character" size="sm" :disabled="position <= 0" @click="openSibling(-1)" />
        <UiIconButton :icon="ChevronRight" label="Next character" size="sm" :disabled="position >= cast.characters.length - 1" @click="openSibling(1)" />
      </div>
    </nav>

    <div v-if="!editor.debugData" class="flex justify-center py-16"><UiSpinner label="Loading" /></div>
    <UiEmptyState v-else-if="!draft" :icon="SearchX" :title="`No character “${heroId}”`" description="It may have been deleted.">
      <template #action>
        <UiButton @click="backToList">Back to the characters</UiButton>
      </template>
    </UiEmptyState>
    <template v-else>
      <UiTabs v-model="panel" :tabs="tabs" label="Character sections" />
      <UiCard>
        <div v-show="panel === 'general'" class="space-y-6">
          <HeroPresetForm
            v-model="draft"
            :known-tags="cast.selection.known_tags"
            :is-saved="!isDirty"
            :generator="heroGenerator"
            :show-stats="false"
            delete-label="Delete character"
            @draw-portrait="portraitAction('draw')"
            @upload-portrait="portraitAction('upload')"
            @delete="remove"
          />
          <UiSection title="Voice" class="border-t border-wb-line pt-6">
            <UiField label="Speaking voice" hint="Used when the hero's lines are read aloud.">
              <NpcVoicePicker v-model="draft.voice" :voice-list="editor.voiceList" :npc-name="draft.name" :adventure-id="editor.adventureId" />
            </UiField>
          </UiSection>
        </div>
        <template v-if="hasRules">
          <ProtagonistStatsPanel v-if="panel === 'stats'" v-model="draft" />
          <ProtagonistEquipmentPanel
            v-if="panel === 'equipment'"
            v-model="draft.starting_equipment"
            :reference-options="editor.referenceOptions"
            :holder="holder"
            :assigned-ids="assignedIds"
            @create-new-item="createItem"
          />
          <ProtagonistInventoryPanel
            v-if="panel === 'inventory'"
            v-model="draft.starting_inventory"
            :reference-options="editor.referenceOptions"
            :holder="holder"
            :assigned-ids="assignedIds"
            @create-new-item="createItem"
          />
          <CharacterCombatPanel v-if="panel === 'combat'" :character="draft" />
        </template>
        <ProtagonistTriggersPanel v-if="panel === 'triggers'" v-model="draft" />
      </UiCard>
    </template>

    <UiSaveBar :dirty="isDirty" :count="changedCount" :saving="isSaving" @save="save" @discard="reset" />
  </div>
</template>
