<script setup lang="ts">
/**
 * One library character: the hero sheet as a draft saved through the save bar, portrait
 * drawing and upload, `.twe` export, duplicate and delete.
 */
import { computed, ref } from 'vue'
import { onBeforeRouteUpdate } from 'vue-router'
import { Copy, Download } from 'lucide-vue-next'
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
import HeroPresetForm from '@/components/editor/protagonist/heroes/HeroPresetForm.vue'
import CharacterPortraitModal from './CharacterPortraitModal.vue'

const props = defineProps<{
  character: LibraryCharacter
  styleOptions: string[]
  knownTags: string[]
}>()

const emit = defineEmits<{
  changed: [character: LibraryCharacter]
  duplicated: [character: LibraryCharacter]
  deleted: [id: string]
}>()

const confirm = useConfirm()
const toast = useToast()

const { draft, isDirty, changedCount, isSaving, reset, commit } = useDraft<HeroPreset>(() => props.character.sheet)
useUnsavedGuard(isDirty)
onBeforeRouteUpdate(async () => {
  if (!isDirty.value) return true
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
      <UiButton size="sm" :icon="Download" :disabled="busy" @click="exportBundle">Export .twe</UiButton>
      <UiButton size="sm" :icon="Copy" :disabled="busy" @click="duplicate">Duplicate</UiButton>
    </template>
  </PageHeader>

  <UiCard>
    <HeroPresetForm
      v-model="draft"
      :known-tags="knownTags"
      :is-saved="!isDirty"
      :generator="libraryCharacterGenerator"
      note="Vitals and attributes are the character's start values; each adventure gives its own starting kit."
      delete-label="Delete character"
      @draw-portrait="portraitOpen = true"
      @upload-portrait="uploadInput?.click()"
      @delete="remove"
    />
  </UiCard>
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
