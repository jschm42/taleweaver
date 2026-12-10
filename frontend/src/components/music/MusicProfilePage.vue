<script setup lang="ts">
/** One music profile: its name, shuffle and one playlist per game situation. */
import { computed } from 'vue'
import { Trash2 } from 'lucide-vue-next'
import { MUSIC_SITUATIONS, type MusicProfile, type MusicSituation } from '@/types/playerMusic'
import type { MusicLibraryState } from '@/composables/useMusicLibrary'
import { useConfirm } from '@/composables/useDialogs'
import { useDraft } from '@/composables/useDraft'
import { useToast } from '@/composables/useToast'
import { useUnsavedGuard } from '@/composables/useUnsavedGuard'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import MusicPlaylistEditor from './MusicPlaylistEditor.vue'

const props = defineProps<{ profile: MusicProfile; library: MusicLibraryState }>()
const emit = defineEmits<{ deleted: [] }>()

const confirm = useConfirm()
const toast = useToast()
const { draft, isDirty, changedCount, isSaving, reset, commit } = useDraft<MusicProfile>(() => props.profile)
useUnsavedGuard(isDirty)

const isActive = computed(() => props.library.preferences.value.profile_id === props.profile.id)

function playlist(situation: MusicSituation) {
  return computed({
    get: () => draft.value.situations[situation] ?? [],
    set: (ids: string[]) => {
      draft.value.situations = { ...draft.value.situations, [situation]: ids }
    },
  })
}

const playlists = Object.fromEntries(MUSIC_SITUATIONS.map((s) => [s.id, playlist(s.id)]))

async function save(): Promise<void> {
  if (!draft.value.name.trim()) {
    toast.error('A profile needs a name.')
    return
  }
  try {
    const { name, shuffle, situations } = draft.value
    if (await commit(() => props.library.saveProfile(props.profile.id, { name, shuffle, situations }))) {
      toast.success('Profile saved.')
    }
  } catch (err) {
    toast.error(err instanceof Error && err.message ? err.message : 'Failed to save the profile.')
  }
}

async function remove(): Promise<void> {
  const ok = await confirm({
    title: 'Delete profile?',
    message: `"${props.profile.name}" is deleted. Its tracks stay in your library.`,
    confirmLabel: 'Delete',
    danger: true,
  })
  if (!ok) return
  await props.library.deleteProfile(props.profile.id)
  emit('deleted')
}
</script>

<template>
  <PageHeader :title="props.profile.name" description="One playlist per game situation, played in your adventures.">
    <template #actions>
      <UiButton size="sm" variant="danger" :icon="Trash2" @click="remove">Delete</UiButton>
    </template>
  </PageHeader>
  <UiNotice v-if="!isActive" tone="info">This profile is not active. Choose it on the Playback page to hear it.</UiNotice>
  <UiCard>
    <div class="space-y-6">
      <div class="flex flex-wrap items-end gap-6">
        <UiField label="Name" class="w-full sm:w-72">
          <UiInput v-model="draft.name" />
        </UiField>
        <UiToggle v-model="draft.shuffle" label="Shuffle" description="Random order, no track twice in a row." />
      </div>
      <UiNotice v-if="!props.library.tracks.value.length" tone="info">
        Your library has no tracks yet. Add some on the Tracks page first.
      </UiNotice>
      <MusicPlaylistEditor
        v-for="situation in MUSIC_SITUATIONS"
        :key="situation.id"
        v-model="playlists[situation.id].value"
        :label="situation.label"
        :hint="situation.hint"
        :empty="situation.empty"
        :tracks="props.library.tracks.value"
      />
    </div>
  </UiCard>
  <UiSaveBar :dirty="isDirty" :count="changedCount" :saving="isSaving" @save="save" @discard="reset" />
</template>
