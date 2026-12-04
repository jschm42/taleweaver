<script setup lang="ts">
/**
 * Detail page of one selectable hero preset (route adventure-editor-hero): the hero sheet as a
 * draft saved through the save bar, AI generation with the adventure's setting, portrait and
 * delete. The other presets, the selection settings and the kit stay on the Protagonist page.
 * Spec: docs/specs/selectable_protagonists.md.
 */
import { computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, ChevronLeft, ChevronRight, SearchX } from 'lucide-vue-next'
import { api } from '@/composables/useApi'
import { useEditor } from '@/composables/editor/editorContext'
import { useConfirm } from '@/composables/useDialogs'
import { useDraft } from '@/composables/useDraft'
import { useToast } from '@/composables/useToast'
import { useUnsavedGuard } from '@/composables/useUnsavedGuard'
import type { CharacterGenerator, HeroPreset } from '@/types/heroes'
import HeroPresetForm from '@/components/editor/protagonist/heroes/HeroPresetForm.vue'
import { DEFAULT_HERO_ID, castOf } from '@/components/editor/protagonist/heroes/heroCast'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiIdTag from '@/components/ui/UiIdTag.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'

const editor = useEditor()
const route = useRoute()
const router = useRouter()
const confirm = useConfirm()
const toast = useToast()

const heroId = computed(() => String(route.params.heroId ?? ''))
const cast = computed(() => castOf(editor.debugData?.adventure as Record<string, unknown> | undefined))
const position = computed(() => cast.value.presets.findIndex((p) => p.id === heroId.value))
const saved = computed<HeroPreset | null>(() => cast.value.presets[position.value] ?? null)

const { draft, isDirty, changedCount, isSaving, reset, commit } = useDraft<HeroPreset | null>(() => saved.value)
useUnsavedGuard(isDirty)

/** A portrait drawn or uploaded meanwhile is stored at once; the draft takes it over. */
watch(
  () => saved.value?.profile_image,
  (image) => {
    if (draft.value && image !== undefined) draft.value.profile_image = image
  },
)

/** AI presets for this adventure; its known tags and (switchable) setting shape them. */
const heroGenerator: CharacterGenerator = {
  withSetting: true,
  generate: (request) => api.generateHero(editor.adventureId, request),
  suggest: (request) => api.suggestHeroIdea(editor.adventureId, request),
}

function backToList(): void {
  void router.push({
    name: 'adventure-editor',
    params: { adventureId: editor.adventureId },
    query: { tab: 'protagonist', panel: 'heroes' },
  })
}

function openSibling(step: number): void {
  const next = cast.value.presets[position.value + step]
  if (next) void router.push({ params: { heroId: next.id } })
}

function portraitAction(kind: 'draw' | 'upload'): void {
  const preset = draft.value
  if (!preset) return
  if (kind === 'draw') editor.openRegenerateDialog('protagonist', preset.id, preset.name)
  else editor.openUploadPicker('protagonist', preset.id, preset.name)
}

async function save(): Promise<void> {
  if (!draft.value?.name.trim()) {
    toast.warn('The hero needs a name.')
    return
  }
  try {
    await commit(async (value) => {
      const presets = cast.value.presets.map((p) => (p.id === heroId.value && value ? value : p))
      await api.saveHeroCast(editor.adventureId, { presets })
      await editor.fetchDebugInfo()
    })
    toast.success('Hero saved.')
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : 'Failed to save the hero.')
  }
}

async function remove(): Promise<void> {
  const name = saved.value?.name || heroId.value
  const ok = await confirm({
    title: `Delete ${name}?`,
    message: 'The hero is removed from this adventure. Running sessions keep playing it.',
    confirmLabel: 'Delete hero',
    danger: true,
  })
  if (!ok) return
  const { presets, selection } = cast.value
  const wasDefault = selection.default_hero_id === heroId.value
  try {
    await api.saveHeroCast(editor.adventureId, {
      presets: presets.filter((p) => p.id !== heroId.value),
      ...(wasDefault ? { selection: { ...selection, default_hero_id: DEFAULT_HERO_ID } } : {}),
    })
    reset()
    await editor.fetchDebugInfo()
    toast.success('Hero deleted.')
    backToList()
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : 'Failed to delete the hero.')
  }
}
</script>

<template>
  <div class="space-y-4">
    <nav class="flex flex-wrap items-center justify-between gap-3" aria-label="Breadcrumb">
      <div class="flex min-w-0 items-center gap-2">
        <UiButton variant="ghost" size="sm" :icon="ArrowLeft" @click="backToList">Selectable heroes</UiButton>
        <span class="wb-hint" aria-hidden="true">/</span>
        <span class="wb-subheading truncate">{{ saved?.name || heroId }}</span>
        <UiIdTag :value="heroId" />
      </div>
      <div v-if="position >= 0" class="flex items-center gap-1">
        <span class="wb-hint tabular-nums">{{ position + 1 }} / {{ cast.presets.length }}</span>
        <UiIconButton :icon="ChevronLeft" label="Previous hero" size="sm" :disabled="position <= 0" @click="openSibling(-1)" />
        <UiIconButton :icon="ChevronRight" label="Next hero" size="sm" :disabled="position >= cast.presets.length - 1" @click="openSibling(1)" />
      </div>
    </nav>

    <div v-if="!editor.debugData" class="flex justify-center py-16"><UiSpinner label="Loading" /></div>
    <UiEmptyState v-else-if="!draft" :icon="SearchX" :title="`No hero “${heroId}”`" description="It may have been deleted.">
      <template #action>
        <UiButton @click="backToList">Back to the heroes</UiButton>
      </template>
    </UiEmptyState>
    <UiCard v-else>
      <HeroPresetForm
        v-model="draft"
        :known-tags="cast.selection.known_tags"
        :is-saved="!isDirty"
        :generator="heroGenerator"
        @draw-portrait="portraitAction('draw')"
        @upload-portrait="portraitAction('upload')"
        @delete="remove"
      />
    </UiCard>

    <UiSaveBar :dirty="isDirty" :count="changedCount" :saving="isSaving" @save="save" @discard="reset" />
  </div>
</template>
