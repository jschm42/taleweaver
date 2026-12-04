<script setup lang="ts">
/**
 * "Selectable heroes" tab of the Protagonist page: whether the player picks a hero at session
 * start, the hero presets next to the protagonist (the default hero) and the starting kit's tag
 * extras. Edited as one draft, saved through the save bar.
 * Spec: docs/specs/selectable_protagonists.md.
 */
import { computed, ref } from 'vue'
import { Plus, UserRound } from 'lucide-vue-next'
import { api } from '@/composables/useApi'
import { useEditor } from '@/composables/editor/editorContext'
import { useConfirm, usePrompt } from '@/composables/useDialogs'
import { useDraft } from '@/composables/useDraft'
import { useToast } from '@/composables/useToast'
import { useUnsavedGuard } from '@/composables/useUnsavedGuard'
import type { CharacterGenerator } from '@/types/heroes'
import { getImageUrl } from '@/utils/game_icons'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiMultiCombobox from '@/components/ui/UiMultiCombobox.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import HeroPresetForm from './HeroPresetForm.vue'
import KitExtrasEditor from './KitExtrasEditor.vue'
import LibraryHeroSettings from './LibraryHeroSettings.vue'
import { DEFAULT_HERO_ID, MAX_PRESETS, castOf, cleanTags, newPreset, type HeroCastDraft } from './heroCast'

const editor = useEditor()
const confirm = useConfirm()
const prompt = usePrompt()
const toast = useToast()

const adventure = computed(() => editor.debugData?.adventure as Record<string, unknown> | undefined)
const { draft, isDirty, changedCount, isSaving, reset, commit } = useDraft<HeroCastDraft>(() => castOf(adventure.value))
useUnsavedGuard(isDirty)

const selectedId = ref('')
const savedIds = computed(() => new Set(castOf(adventure.value).presets.map((p) => p.id)))
const selectedIndex = computed(() => draft.value.presets.findIndex((p) => p.id === selectedId.value))
const defaultHeroName = computed(() => String(editor.debugData?.protagonist?.name || 'Protagonist'))
const itemIds = computed(() =>
  ((editor.debugData?.objects ?? []) as { id?: string }[]).map((o) => String(o.id || '')).filter(Boolean),
)

/** AI presets for this adventure; its known tags and (switchable) setting shape them. */
const heroGenerator: CharacterGenerator = {
  withSetting: true,
  generate: (request) => api.generateHero(editor.adventureId, request),
  suggest: (request) => api.suggestHeroIdea(editor.adventureId, request),
}

const modeOptions = [
  { value: 'fixed' as const, label: 'Fixed hero' },
  { value: 'choose' as const, label: 'Player chooses' },
]
const defaultHeroOptions = computed(() => [
  { value: DEFAULT_HERO_ID, label: `${defaultHeroName.value} (protagonist)` },
  ...draft.value.presets.map((p) => ({ value: p.id, label: p.name || p.id })),
])
const knownTags = computed({
  get: () => draft.value.selection.known_tags,
  set: (value: string[]) => {
    draft.value.selection.known_tags = cleanTags(value)
  },
})
const defaultTags = computed({
  get: () => draft.value.selection.default_tags,
  set: (value: string[]) => {
    draft.value.selection.default_tags = cleanTags(value)
  },
})

async function addPreset(): Promise<void> {
  const name = await prompt({
    title: 'New hero',
    label: 'Name',
    placeholder: 'e.g. Mira Vex',
    validate: (v) => (v.trim() ? null : 'Enter a name.'),
  })
  if (!name) return
  const taken = new Set(draft.value.presets.map((p) => p.id))
  const preset = newPreset(name.trim(), taken)
  draft.value.presets.push(preset)
  selectedId.value = preset.id
}

async function deletePreset(index: number): Promise<void> {
  const preset = draft.value.presets[index]
  const ok = await confirm({
    title: `Delete ${preset.name || preset.id}?`,
    message: 'The hero is removed when you save. Running sessions keep playing it.',
    confirmLabel: 'Delete hero',
    danger: true,
  })
  if (!ok) return
  draft.value.presets.splice(index, 1)
  if (draft.value.selection.default_hero_id === preset.id) draft.value.selection.default_hero_id = DEFAULT_HERO_ID
  selectedId.value = ''
}

function portraitAction(kind: 'draw' | 'upload'): void {
  const preset = draft.value.presets[selectedIndex.value]
  if (!preset) return
  if (kind === 'draw') editor.openRegenerateDialog('protagonist', preset.id, preset.name)
  else editor.openUploadPicker('protagonist', preset.id, preset.name)
}

async function save(): Promise<void> {
  if (draft.value.presets.some((p) => !p.name.trim())) {
    toast.warn('Every hero needs a name.')
    return
  }
  try {
    await commit(async (value) => {
      await api.saveHeroCast(editor.adventureId, {
        presets: value.presets,
        selection: value.selection,
        kit_extras: value.kitExtras.map((e) => ({ ...e, tag: cleanTags([e.tag])[0] ?? '' })),
      })
      await editor.fetchDebugInfo()
    })
    toast.success('Heroes saved.')
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : 'Failed to save the heroes.')
  }
}
</script>

<template>
  <div class="space-y-6">
    <UiCard title="Hero selection" description="Let the player pick who plays when a session starts.">
      <div class="grid gap-4 md:grid-cols-2">
        <UiField label="Mode">
          <UiSegmented v-model="draft.selection.mode" :options="modeOptions" label="Hero selection mode" />
        </UiField>
        <UiField label="Preselected hero" hint="Plays in fixed mode; preselected when the player chooses.">
          <UiSelect v-model="draft.selection.default_hero_id" :options="defaultHeroOptions" />
        </UiField>
        <UiField label="Tags of the protagonist" hint="Tags of the default hero, for scripts and kit extras.">
          <UiMultiCombobox v-model="defaultTags" :options="knownTags" placeholder="Add tags..." />
        </UiField>
        <UiField label="Teaser of the protagonist" hint="One line on the selection card.">
          <UiInput v-model="draft.selection.default_teaser" />
        </UiField>
        <UiField
          label="Known tags"
          class="md:col-span-2"
          hint="Tags this adventure reacts to; suggested in the hero forms."
          info="Scripts read them with tw.player.has_tag('mage'). Use {hero} and {hero_role} in the plot, intro, quests and cut-scenes for the chosen hero's name and role."
        >
          <UiMultiCombobox v-model="knownTags" :options="knownTags" placeholder="Add tags..." />
        </UiField>
      </div>
    </UiCard>

    <UiCard title="Heroes" description="Presets the player can pick besides the protagonist.">
      <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <button
          v-for="preset in draft.presets"
          :key="preset.id"
          type="button"
          :class="[
            'flex items-center gap-3 rounded-md border bg-wb-surface p-2 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent',
            preset.id === selectedId ? 'border-wb-accent' : 'border-wb-line hover:border-wb-line-strong',
          ]"
          @click="selectedId = preset.id"
        >
          <span class="flex h-14 w-10 shrink-0 items-center justify-center overflow-hidden rounded-md bg-wb-sunken">
            <img v-if="preset.profile_image" :src="getImageUrl(preset.profile_image) || preset.profile_image" alt="" class="h-full w-full object-cover" />
            <UserRound v-else class="h-5 w-5 text-wb-muted" />
          </span>
          <span class="min-w-0">
            <span class="wb-label block truncate">{{ preset.name || preset.id }}</span>
            <span class="wb-hint block truncate">{{ preset.role || 'No role' }}</span>
          </span>
        </button>
      </div>
      <p v-if="!draft.presets.length" class="wb-hint">
        No presets yet: {{ draft.selection.allow_library ? 'the protagonist and the players\' own characters can be played' : 'only the protagonist can be played' }}.
      </p>
      <UiButton class="mt-3" size="sm" :icon="Plus" :disabled="draft.presets.length >= MAX_PRESETS" @click="addPreset">New hero</UiButton>
    </UiCard>

    <UiCard v-if="selectedIndex >= 0" :title="draft.presets[selectedIndex].name || draft.presets[selectedIndex].id">
      <HeroPresetForm
        v-model="draft.presets[selectedIndex]"
        :known-tags="draft.selection.known_tags"
        :is-saved="savedIds.has(draft.presets[selectedIndex].id) && !isDirty"
        :generator="heroGenerator"
        @draw-portrait="portraitAction('draw')"
        @upload-portrait="portraitAction('upload')"
        @delete="deletePreset(selectedIndex)"
      />
    </UiCard>

    <UiCard title="Players' own characters" description="Let players start with a character from their library.">
      <LibraryHeroSettings v-model="draft.selection" />
    </UiCard>

    <UiCard title="Starting kit extras" description="Extra items for heroes with a tag, on top of the default kit.">
      <KitExtrasEditor v-model="draft.kitExtras" :item-ids="itemIds" />
    </UiCard>

    <UiSaveBar :dirty="isDirty" :count="changedCount" :saving="isSaving" @save="save" @discard="reset" />
  </div>
</template>
