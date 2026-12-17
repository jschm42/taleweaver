<script setup lang="ts">
/**
 * Characters page (nav "Protagonist"): a tile per playable character of the adventure, each
 * edited on its own page (CharacterDetailPage), plus who players may play (the prepared
 * characters, their own characters, or both), the selection settings and the settings for
 * players' own characters with their kit. These settings are one draft, saved through the save
 * bar; "New character" stores the character at once. An adventure that offers prepared
 * characters cannot be started without one (players may still play as Ghost).
 * Spec: docs/specs/selectable_protagonists.md.
 */
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { Plus, Star, UserRound } from 'lucide-vue-next'
import { api } from '@/composables/useApi'
import { useEditor } from '@/composables/editor/editorContext'
import { usePrompt } from '@/composables/useDialogs'
import { useDraft } from '@/composables/useDraft'
import { useToast } from '@/composables/useToast'
import { useUnsavedGuard } from '@/composables/useUnsavedGuard'
import { getImageUrl } from '@/utils/game_icons'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiField from '@/components/ui/UiField.vue'
import UiMultiCombobox from '@/components/ui/UiMultiCombobox.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiRadioCards from '@/components/ui/UiRadioCards.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiSection from '@/components/ui/UiSection.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import ProtagonistEquipmentPanel from '@/components/editor/protagonist/ProtagonistEquipmentPanel.vue'
import ProtagonistInventoryPanel from '@/components/editor/protagonist/ProtagonistInventoryPanel.vue'
import { LIBRARY_KIT_HOLDER } from '@/components/editor/items/itemHolders'
import LibraryHeroSettings from '@/components/editor/protagonist/heroes/LibraryHeroSettings.vue'
import { MAX_PRESETS, castOf, cleanTags, newCharacter } from '@/components/editor/protagonist/heroes/heroCast'
import type { HeroSources } from '@/types/heroes'

const editor = useEditor()
const router = useRouter()
const prompt = usePrompt()
const toast = useToast()

const adventure = computed(() => editor.debugData?.adventure as Record<string, unknown> | undefined)
const characters = computed(() => castOf(adventure.value).characters)
const hasRules = computed(() => editor.form.rule_enforcement_mode !== 'chat')
const { draft, isDirty, changedCount, isSaving, reset, commit } = useDraft(() => castOf(adventure.value).selection)
useUnsavedGuard(isDirty)

const sourceOptions: { value: HeroSources; label: string; description: string }[] = [
  { value: 'adventure', label: 'Prepared characters', description: 'Players play the characters below.' },
  { value: 'library', label: 'Own characters', description: 'Players bring or create their own character.' },
  { value: 'both', label: 'Both', description: 'Players pick prepared or own at the start.' },
]
const offersPrepared = computed(() => draft.value.hero_sources !== 'library')
const offersOwn = computed(() => draft.value.hero_sources !== 'adventure')

// "Both" is read as "all prepared characters plus own ones": picking it with several characters
// lets the player choose. Only the author's pick switches (not a reload of the draft); the mode
// may be set back to fixed afterwards.
const heroSources = computed({
  get: () => draft.value.hero_sources,
  set: (value: HeroSources) => {
    if (value === 'both' && draft.value.hero_sources !== 'both' && characters.value.length > 1) {
      draft.value.mode = 'choose'
    }
    draft.value.hero_sources = value
  },
})

const kitItemIds = computed(() => [
  ...draft.value.library_kit.inventory,
  ...Object.values(draft.value.library_kit.equipment),
])

const modeOptions = [
  { value: 'fixed' as const, label: 'Fixed character' },
  { value: 'choose' as const, label: 'Player chooses' },
]
const defaultOptions = computed(() => characters.value.map((c) => ({ value: c.id, label: c.name || c.id })))
const knownTags = computed({
  get: () => draft.value.known_tags,
  set: (value: string[]) => {
    draft.value.known_tags = cleanTags(value)
  },
})

function portraitOf(image: string | null): string {
  return image ? getImageUrl(image) || image : ''
}

function openCharacter(id: string): void {
  void router.push({ name: 'adventure-editor-hero', params: { adventureId: editor.adventureId, heroId: id } })
}

/** Stores the new character right away (the settings stay in the draft) and opens it. */
async function addCharacter(): Promise<void> {
  const name = await prompt({
    title: 'New character',
    label: 'Name',
    placeholder: 'e.g. Mira Vex',
    validate: (v) => (v.trim() ? null : 'Enter a name.'),
  })
  if (!name) return
  const character = newCharacter(name.trim(), new Set(characters.value.map((c) => c.id)))
  try {
    await api.saveHeroCast(editor.adventureId, { presets: [...characters.value, character] })
    await editor.fetchDebugInfo()
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : 'Failed to add the character.')
    return
  }
  openCharacter(character.id)
}

async function save(): Promise<void> {
  try {
    await commit(async (value) => {
      // allow_library follows the sources (servers before hero_sources only read the flag).
      const selection = { ...value, allow_library: value.hero_sources !== 'adventure' }
      await api.saveHeroCast(editor.adventureId, { selection })
      await editor.fetchDebugInfo()
    })
    toast.success('Character settings saved.')
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : 'Failed to save the character settings.')
  }
}
</script>

<template>
  <div class="space-y-6">
    <PageHeader
      title="Characters"
      description="Who the player can play: each character has its own profile, stats, items, combat skills and triggers."
    />

    <UiNotice v-if="!characters.length && offersPrepared" tone="danger" title="The adventure cannot be started without a character">
      Add a character below. Until then players only get the choice to play as Ghost, a plain stand-in protagonist.
    </UiNotice>
    <UiNotice v-else-if="!offersPrepared" tone="info" title="Players play their own characters">
      The characters below are not offered at the start. Players pick one of their own characters or create a new one.
    </UiNotice>

    <UiCard title="Who players can play" description="Prepared characters, players' own characters, or both.">
      <UiRadioCards v-model="heroSources" :options="sourceOptions" label="Who players can play" :columns="3" />
    </UiCard>

    <div class="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
      <button
        v-for="character in characters"
        :key="character.id"
        type="button"
        class="group flex flex-col overflow-hidden rounded-xl border border-wb-line bg-wb-surface text-left hover:border-wb-line-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
        @click="openCharacter(character.id)"
      >
        <span class="relative flex aspect-[2/3] w-full items-center justify-center overflow-hidden bg-wb-sunken">
          <img v-if="character.profile_image" :src="portraitOf(character.profile_image)" alt="" class="h-full w-full object-cover" />
          <UserRound v-else class="h-10 w-10 text-wb-muted" />
          <UiBadge v-if="character.id === draft.default_hero_id" tone="accent" class="absolute left-2 top-2">
            <Star class="h-3 w-3" aria-hidden="true" /> Preselected
          </UiBadge>
        </span>
        <span class="min-w-0 p-3">
          <span class="wb-label block truncate">{{ character.name || character.id }}</span>
          <span class="wb-hint block truncate">{{ character.role || 'No role' }}</span>
        </span>
      </button>
      <button
        v-if="characters.length < MAX_PRESETS"
        type="button"
        class="flex aspect-[2/3] flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-wb-line text-wb-muted hover:border-wb-line-strong hover:text-wb-body focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
        @click="addCharacter"
      >
        <Plus class="h-6 w-6" aria-hidden="true" />
        <span class="wb-label">New character</span>
      </button>
    </div>

    <UiCard v-if="characters.length && offersPrepared" title="Selection" description="Which prepared character plays when a session starts.">
      <div class="grid gap-4 md:grid-cols-2">
        <UiField
          label="Mode"
          :hint="characters.length < 2 ? 'With one character there is nothing to choose.' : offersOwn ? 'Fixed offers only the preselected character next to own ones. Choosing Both switches to Player chooses.' : undefined"
        >
          <UiSegmented v-model="draft.mode" :options="modeOptions" label="Character selection mode" />
        </UiField>
        <UiField label="Preselected character" hint="Plays in fixed mode; preselected when the player chooses.">
          <UiSelect v-model="draft.default_hero_id" :options="defaultOptions" />
        </UiField>
        <UiField
          label="Known tags"
          class="md:col-span-2"
          hint="Tags this adventure reacts to; suggested in the character forms."
          info="Scripts read them with tw.player.has_tag('mage'). Use {hero} and {hero_role} in the plot, intro, quests and cut-scenes for the chosen character's name and role."
        >
          <UiMultiCombobox v-model="knownTags" :options="knownTags" placeholder="Add tags..." />
        </UiField>
      </div>
    </UiCard>

    <UiCard v-if="offersOwn" title="Players' own characters" description="Limits and starting items for characters from the players' libraries.">
      <LibraryHeroSettings v-model="draft" />
      <UiSection
        v-if="hasRules"
        title="Starting items of own characters"
        description="Library characters bring no items; they start with these."
        class="mt-6 border-t border-wb-line pt-6"
      >
        <div class="space-y-6">
          <ProtagonistInventoryPanel
            v-model="draft.library_kit.inventory"
            :reference-options="editor.referenceOptions"
            :holder="LIBRARY_KIT_HOLDER"
            :assigned-ids="kitItemIds"
            :can-create="false"
            hint="Carried at the start."
          />
          <ProtagonistEquipmentPanel
            v-model="draft.library_kit.equipment"
            :reference-options="editor.referenceOptions"
            :holder="LIBRARY_KIT_HOLDER"
            :assigned-ids="kitItemIds"
            :can-create="false"
            hint="Worn at the start."
          />
        </div>
      </UiSection>
    </UiCard>

    <UiSaveBar :dirty="isDirty" :count="changedCount" :saving="isSaving" @save="save" @discard="reset" />
  </div>
</template>
