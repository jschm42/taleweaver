<script setup lang="ts">
/** How the player's music mixes with an adventure's music, and which profile or playlist is active. */
import { computed } from 'vue'
import { Plus } from 'lucide-vue-next'
import type { MusicMode, MusicPreferences } from '@/types/playerMusic'
import type { MusicLibraryState } from '@/composables/useMusicLibrary'
import { useDraft } from '@/composables/useDraft'
import { useToast } from '@/composables/useToast'
import { useUnsavedGuard } from '@/composables/useUnsavedGuard'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiField from '@/components/ui/UiField.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiRadioCards, { type RadioCardOption } from '@/components/ui/UiRadioCards.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { choiceValue, musicChoiceOptions, withChoice } from '@/services/musicChoice'

const props = defineProps<{ library: MusicLibraryState }>()
const emit = defineEmits<{ 'create-profile': [] }>()

const toast = useToast()
const { draft, isDirty, changedCount, isSaving, reset, commit } = useDraft<MusicPreferences>(
  () => props.library.preferences.value,
)
useUnsavedGuard(isDirty)

const MODES: RadioCardOption<MusicMode>[] = [
  {
    value: 'fill',
    label: 'Fill the gaps',
    description: 'The adventure’s music plays where it has some; your music plays everywhere else.',
  },
  {
    value: 'own',
    label: 'My music first',
    description: 'Your music plays everywhere. Music an adventure script starts on purpose still wins.',
  },
  { value: 'adventure', label: 'Adventure only', description: 'Only the adventure’s own music plays.' },
]

const choiceOptions = computed(() => musicChoiceOptions(props.library.profiles.value, props.library.playlists.value))
const choice = computed({
  get: () => choiceValue(draft.value),
  set: (value: string | number | null) => {
    draft.value = withChoice(draft.value, value)
  },
})

async function save(): Promise<void> {
  try {
    if (await commit((value) => props.library.savePreferences(value))) toast.success('Playback settings saved.')
  } catch (err) {
    toast.error(err instanceof Error && err.message ? err.message : 'Failed to save the playback settings.')
  }
}
</script>

<template>
  <PageHeader title="Playback" description="Choose your active music and how it mixes with an adventure's music." />
  <UiCard>
    <div class="space-y-6">
      <UiRadioCards v-model="draft.mode" :options="MODES" label="When to play my music" :columns="3" />
      <UiField
        label="Active music"
        hint="A profile picks a playlist per situation; a single playlist plays everywhere. You can also change it in an adventure's settings."
      >
        <div class="flex flex-wrap gap-2">
          <UiSelect
            v-model="choice"
            :options="choiceOptions"
            placeholder="Nothing (adventure music only)"
            class="w-full sm:w-80"
            :disabled="draft.mode === 'adventure'"
          />
          <UiButton :icon="Plus" @click="emit('create-profile')">New profile</UiButton>
        </div>
      </UiField>
      <UiNotice v-if="draft.mode !== 'adventure' && !draft.profile_id && !draft.playlist_id" tone="info">
        Pick a profile or a playlist, or nothing of your own plays.
      </UiNotice>
    </div>
  </UiCard>
  <UiSaveBar :dirty="isDirty" :count="changedCount" :saving="isSaving" @save="save" @discard="reset" />
</template>
