<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { MessagesSquare, Square } from 'lucide-vue-next'
import { provideEditor } from '@/composables/editor/editorContext'
import { provideAssistantPages } from '@/composables/editor/assistant/assistantPages'
import { routePage } from '@/composables/editor/assistant/editorPageInfo'
import { useEditorFormDraft } from '@/composables/editor/useEditorFormDraft'
import { cloneValue } from '@/composables/useDraft'
import { EDITOR_PAGES, useEditorNavigation } from '@/components/editor/editorNavigation'
import EditorModals from '@/components/editor/EditorModals.vue'
import EntityDetailPage from '@/components/editor/pages/EntityDetailPage.vue'
import CharacterDetailPage from '@/components/editor/pages/CharacterDetailPage.vue'
import RegionBuilderPage from '@/components/editor/pages/RegionBuilderPage.vue'
import { collectScriptEntities, SCRIPT_ENTITIES } from '@/components/editor/scripting/scriptEntities'
import AssistantColumn from '@/components/editor/assistant/AssistantColumn.vue'
import WorkbenchNav from '@/components/workbench/WorkbenchNav.vue'
import WorkbenchShell from '@/components/workbench/WorkbenchShell.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'

/**
 * Adventure editor: Workbench shell, grouped navigation and the AI assistant. State and
 * actions live in useAdventureEditor (provided to the pages through the editor context).
 */
const props = defineProps<{
  adventureId: string
}>()

const route = useRoute()
const router = useRouter()
const editor = provideEditor(props)
provide(
  SCRIPT_ENTITIES,
  computed(() =>
    collectScriptEntities({
      references: editor.referenceOptions,
      exits: editor.debugData?.exits,
      quests: editor.adventure?.quests,
      chapters: editor.adventure?.sequences,
    }),
  ),
)
const { groups, validation } = useEditorNavigation(editor)
const assistantOpen = ref(false)
const assistant = ref<InstanceType<typeof AssistantColumn> | null>(null)
// Adventure settings: edited on several pages, saved together through the save bar.
const formDraft = useEditorFormDraft(editor)
const assistantPages = provideAssistantPages(() => routePage(editor, route))
assistantPages.addDraft({
  kind: () => 'adventure',
  unsaved: () => Object.fromEntries(formDraft.changedFields.value.map((key) => [key, cloneValue((editor.form as Record<string, unknown>)[key])])),
  restore: (values) => Object.assign(editor.form, values),
})

const WIDE_PAGES = new Set(['map', 'scenes', 'scripts', 'triggers', 'validation'])
const isEntityPage = computed(() => route.name === 'adventure-editor-entity')
const isRegionBuilder = computed(() => route.name === 'adventure-editor-region-build')
const isHeroPage = computed(() => route.name === 'adventure-editor-hero')
// Sub-pages with their own route and save model: no shell save bar, the nav marks their parent.
const isSubPage = computed(() => isEntityPage.value || isRegionBuilder.value || isHeroPage.value)
const page = computed(() => {
  if (isEntityPage.value) return EntityDetailPage
  if (isRegionBuilder.value) return RegionBuilderPage
  if (isHeroPage.value) return CharacterDetailPage
  return EDITOR_PAGES[editor.activeTab] ?? EDITOR_PAGES.world
})
const pageKey = computed(() => {
  if (isEntityPage.value) return `entity-${String(route.params.entityId)}`
  if (isRegionBuilder.value) return `region-build-${String(route.params.sectionId)}`
  if (isHeroPage.value) return `hero-${String(route.params.heroId)}`
  return editor.activeTab
})
const activeNav = computed(() => {
  if (isRegionBuilder.value) return 'regions'
  if (isHeroPage.value) return 'protagonist'
  return editor.activeTab
})

function selectPage(key: string): void {
  if (!(key in EDITOR_PAGES)) return
  if (route.name !== 'adventure-editor') {
    void router.push({ name: 'adventure-editor', params: { adventureId: props.adventureId }, query: { ...route.query, tab: key, panel: undefined } })
  }
  editor.activeTab = key as typeof editor.activeTab
}

// The open page lives in the URL (?tab=scripts) on the editor's main route.
watch(
  () => route.query.tab,
  (tab) => {
    if (route.name === 'adventure-editor' && typeof tab === 'string' && tab in EDITOR_PAGES) {
      editor.activeTab = tab as typeof editor.activeTab
    }
  },
  { immediate: true },
)

watch(
  () => editor.activeTab,
  (tab) => {
    if (route.name === 'adventure-editor' && route.query.tab !== tab) {
      // A page's own tab (?panel=) does not carry over to the next page.
      void router.replace({ query: { ...route.query, tab, panel: undefined } })
    }
  },
)

function handleShortcut(event: KeyboardEvent): void {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    openAssistant()
  }
}

function openAssistant(): void {
  if (assistantOpen.value) assistant.value?.focus()
  assistantOpen.value = true
}

onMounted(() => window.addEventListener('keydown', handleShortcut))
onBeforeUnmount(() => window.removeEventListener('keydown', handleShortcut))
</script>

<template>
  <WorkbenchShell
    :title="editor.adventure?.title || 'Adventure editor'"
    subtitle="Adventure editor"
    back-label="Back to the portal"
    :page-key="pageKey"
    :wide="!isSubPage && WIDE_PAGES.has(editor.activeTab)"
    @back="editor.goBack"
  >
    <template #nav>
      <WorkbenchNav :groups="groups" :active="activeNav" @select="selectPage" />
    </template>

    <template #bar-actions>
      <UiIconButton :icon="MessagesSquare" variant="ai" label="Open the assistant" class="max-sm:h-10 max-sm:w-10" @click="openAssistant" />
    </template>

    <template #footer="{ closeMenu }">
      <div class="space-y-2">
        <WorkbenchNav :groups="[validation]" :active="editor.activeTab" @select="selectPage" />
        <UiButton variant="ai" size="sm" :icon="MessagesSquare" block title="Open the assistant (Ctrl+K)" @click="closeMenu(); openAssistant()">
          Assistant
        </UiButton>
        <UiButton v-if="editor.isGenerating" variant="danger" size="sm" :icon="Square" block @click="editor.stopAllGenerations">
          Stop generation
        </UiButton>
      </div>
    </template>

    <UiNotice v-if="editor.adventure?.cover_source_adventure_name" tone="info">
      This adventure is a cover of “{{ editor.adventure.cover_source_adventure_name }}”.
    </UiNotice>

    <div v-if="editor.isLoading" class="flex justify-center py-24">
      <UiSpinner size="lg" label="Loading the adventure" />
    </div>
    <component :is="page" v-else :key="pageKey" />

    <UiSaveBar
      v-if="!isSubPage"
      :dirty="formDraft.isDirty.value"
      :count="formDraft.changedFields.value.length"
      :saving="editor.isSaving"
      :error-count="formDraft.errorCount.value"
      @save="formDraft.save"
      @discard="formDraft.discard"
    />

    <EditorModals />

    <template #aside>
      <AssistantColumn ref="assistant" v-model:open="assistantOpen" :pages="assistantPages" />
    </template>
  </WorkbenchShell>
</template>
