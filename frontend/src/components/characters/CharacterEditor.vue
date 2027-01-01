<script setup lang="ts">
/**
 * One library character, laid out like a character page of the adventure editor: one tab per
 * part (tab in `?panel=`): profile with AI generation, stats, combat (special attacks and
 * talents). The sheet is one draft saved through the save bar; portrait drawing and upload,
 * `.twe` export, duplicate and delete run at once.
 */
import { computed, ref } from 'vue'
import { onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { Copy, Download, MessageSquarePlus } from 'lucide-vue-next'
import type { HeroPreset, LibraryCharacter, PortraitRequest } from '@/types/heroes'
import { characterLibraryService, libraryCharacterGenerator } from '@/services/characterLibraryService'
import { confirmDialog, useConfirm } from '@/composables/useDialogs'
import { useDraft } from '@/composables/useDraft'
import { useToast } from '@/composables/useToast'
import { useUnsavedGuard } from '@/composables/useUnsavedGuard'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiTabs from '@/components/ui/UiTabs.vue'
import HeroPresetForm from '@/components/editor/protagonist/heroes/HeroPresetForm.vue'
import ProtagonistStatsPanel from '@/components/editor/protagonist/ProtagonistStatsPanel.vue'
import CharacterPortraitModal from './CharacterPortraitModal.vue'
import CharacterSkillsPanel from './CharacterSkillsPanel.vue'

type PanelId = 'general' | 'stats' | 'combat'

const props = defineProps<{
  character: LibraryCharacter
  styleOptions: string[]
  knownTags: string[]
}>()

const emit = defineEmits<{
  changed: [character: LibraryCharacter]
  duplicated: [character: LibraryCharacter]
  deleted: [id: string]
  chat: [id: string]
}>()

const confirm = useConfirm()
const toast = useToast()
const route = useRoute()
const router = useRouter()

const { draft, isDirty, changedCount, isSaving, reset, commit } = useDraft<HeroPreset>(() => props.character.sheet)
useUnsavedGuard(isDirty)
onBeforeRouteUpdate(async (to, from) => {
  // Switching tabs keeps the draft; only another character asks.
  if (!isDirty.value || to.params.characterId === from.params.characterId) return true
  return confirmDialog({
    title: 'Discard unsaved changes?',
    message: 'You have changes to this character that are not saved yet.',
    confirmLabel: 'Discard changes',
    cancelLabel: 'Keep editing',
    danger: true,
  })
})

const portraitOpen = ref(false)
const drawing = ref(false)
const busy = ref(false)
const uploadInput = ref<HTMLInputElement | null>(null)
const title = computed(() => props.character.sheet.name || 'Character')
const skillsInvalid = ref(false)

const tabs = computed(() => [
  { id: 'general' as const, label: 'General' },
  { id: 'stats' as const, label: 'Stats' },
  {
    id: 'combat' as const,
    label: 'Combat',
    count: draft.value.special_actions.length + draft.value.talents.length || null,
  },
])

const panel = computed<PanelId>({
  get: () => tabs.value.find((tab) => tab.id === route.query.panel)?.id ?? 'general',
  set: (value) => {
    void router.replace({ query: { ...route.query, panel: value === 'general' ? undefined : value } })
  },
})

function errorText(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback
}

/** A portrait change returns the stored sheet; keep the unsaved edits, take the new image. */
function adoptPortrait(updated: LibraryCharacter): void {
  emit('changed', updated)
  draft.value.profile_image = updated.sheet.profile_image
}

async function save(): Promise<void> {
  if (!draft.value.name.trim()) {
    toast.warn('The character needs a name.')
    return
  }
  if (skillsInvalid.value) {
    toast.warn('Fix the special attacks or talents on the Combat tab first.')
    panel.value = 'combat'
    return
  }
  try {
    await commit(async (value) => emit('changed', await characterLibraryService.update(props.character.id, value)))
    toast.success('Character saved.')
  } catch (error: unknown) {
    toast.error(errorText(error, 'Failed to save the character.'))
  }
}

async function drawPortrait(request: PortraitRequest): Promise<void> {
  drawing.value = true
  try {
    adoptPortrait(await characterLibraryService.drawPortrait(props.character.id, request))
    portraitOpen.value = false
    toast.success('Portrait drawn.')
  } catch (error: unknown) {
    toast.error(errorText(error, 'Failed to draw the portrait.'))
  } finally {
    drawing.value = false
  }
}

async function uploadPortrait(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  try {
    adoptPortrait(await characterLibraryService.uploadPortrait(props.character.id, file))
    toast.success('Portrait uploaded.')
  } catch (error: unknown) {
    toast.error(errorText(error, 'Failed to upload the portrait.'))
  }
}

async function runAction(action: () => Promise<void>, fallback: string): Promise<void> {
  busy.value = true
  try {
    await action()
  } catch (error: unknown) {
    toast.error(errorText(error, fallback))
  } finally {
    busy.value = false
  }
}

function exportBundle(): Promise<void> {
  return runAction(() => characterLibraryService.exportBundle(props.character.id), 'Failed to export the character.')
}

function duplicate(): Promise<void> {
  return runAction(async () => {
    emit('duplicated', await characterLibraryService.duplicate(props.character.id))
    toast.success('Character duplicated.')
  }, 'Failed to duplicate the character.')
}

async function remove(): Promise<void> {
  const ok = await confirm({
    title: `Delete ${title.value}?`,
    message: 'The character and its portrait are deleted for good. Running sessions keep playing it.',
    confirmLabel: 'Delete character',
    danger: true,
  })
  if (!ok) return
  await runAction(async () => {
    await characterLibraryService.remove(props.character.id)
    reset()
    emit('deleted', props.character.id)
    toast.success('Character deleted.')
  }, 'Failed to delete the character.')
}
</script>

<template>
  <PageHeader :title="title" :description="character.sheet.role || 'A hero of your own, ready for any adventure.'">
    <template #actions>
      <UiButton size="sm" :icon="MessageSquarePlus" :disabled="busy" @click="emit('chat', props.character.id)">Chat</UiButton>
      <UiButton size="sm" :icon="Download" :disabled="busy" @click="exportBundle">Export .twe</UiButton>
      <UiButton size="sm" :icon="Copy" :disabled="busy" @click="duplicate">Duplicate</UiButton>
    </template>
  </PageHeader>

  <div class="space-y-4">
    <UiTabs v-model="panel" :tabs="tabs" label="Character sections" />
    <UiCard>
      <HeroPresetForm
        v-show="panel === 'general'"
        v-model="draft"
        :known-tags="knownTags"
        :is-saved="!isDirty"
        :generator="libraryCharacterGenerator"
        :show-stats="false"
        delete-label="Delete character"
        @draw-portrait="portraitOpen = true"
        @upload-portrait="uploadInput?.click()"
        @delete="remove"
      />
      <div v-if="panel === 'stats'" class="space-y-4">
        <p class="wb-hint">Start values; an adventure may cap them, and each adventure gives its own starting kit.</p>
        <ProtagonistStatsPanel v-model="draft" :show-progress="false" />
      </div>
      <!-- Kept mounted, so its problems still block saving from another tab. -->
      <CharacterSkillsPanel v-show="panel === 'combat'" v-model="draft" @invalid="skillsInvalid = $event" />
    </UiCard>
  </div>
  <input ref="uploadInput" type="file" accept="image/png,image/jpeg,image/webp" class="hidden" @change="uploadPortrait" />

  <CharacterPortraitModal
    v-model:open="portraitOpen"
    :name="title"
    :style-options="styleOptions"
    :last-style="character.image_style"
    :drawing="drawing"
    :suggest-prompt="(text: string) => characterLibraryService.suggestPortraitPrompt(character.id, text)"
    @draw="drawPortrait"
  />
  <UiSaveBar :dirty="isDirty" :count="changedCount" :saving="isSaving" @save="save" @discard="reset" />
</template>
