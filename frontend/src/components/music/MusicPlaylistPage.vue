<script setup lang="ts">
/** One of the player's playlists: name, description, a link (e.g. an artist page), shuffle and its tracks. */
import { computed } from 'vue'
import { Play, Trash2 } from 'lucide-vue-next'
import type { MusicPlaylist } from '@/types/playerMusic'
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
import UiTextarea from '@/components/ui/UiTextarea.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import MusicPlaylistEditor from './MusicPlaylistEditor.vue'

const props = defineProps<{ playlist: MusicPlaylist; library: MusicLibraryState }>()
const emit = defineEmits<{ deleted: [] }>()

const confirm = useConfirm()
const toast = useToast()
const { draft, isDirty, changedCount, isSaving, reset, commit } = useDraft<MusicPlaylist>(() => props.playlist)
useUnsavedGuard(isDirty)

const isActive = computed(() => props.library.preferences.value.playlist_id === props.playlist.id)
const description = computed({
  get: () => draft.value.description ?? '',
  set: (value: string) => {
    draft.value.description = value || null
  },
})
const linkUrl = computed({
  get: () => draft.value.link_url ?? '',
  set: (value: string) => {
    draft.value.link_url = value.trim() || null
  },
})

async function save(): Promise<void> {
  if (!draft.value.name.trim()) {
    toast.error('A playlist needs a name.')
    return
  }
  try {
    const { name, shuffle, track_ids } = draft.value
    const input = { name, shuffle, track_ids, description: draft.value.description, link_url: draft.value.link_url }
    if (await commit(() => props.library.savePlaylist(props.playlist.id, input))) toast.success('Playlist saved.')
  } catch (err) {
    toast.error(err instanceof Error && err.message ? err.message : 'Failed to save the playlist.')
  }
}

async function playEverywhere(): Promise<void> {
  try {
    const prefs = props.library.preferences.value
    const mode = prefs.mode === 'adventure' ? 'fill' : prefs.mode
    await props.library.savePreferences({ mode, profile_id: null, playlist_id: props.playlist.id })
    toast.success(`"${props.playlist.name}" now plays in your adventures.`)
  } catch (err) {
    toast.error(err instanceof Error && err.message ? err.message : 'Failed to choose the playlist.')
  }
}

async function remove(): Promise<void> {
  const ok = await confirm({
    title: 'Delete playlist?',
    message: `"${props.playlist.name}" is deleted. Its tracks stay in your library.`,
    confirmLabel: 'Delete',
    danger: true,
  })
  if (!ok) return
  await props.library.deletePlaylist(props.playlist.id)
  emit('deleted')
}
</script>

<template>
  <PageHeader :title="props.playlist.name" description="Tracks in order, for a profile or to play on its own.">
    <template #actions>
      <UiButton v-if="!isActive" size="sm" :icon="Play" @click="playEverywhere">Play in adventures</UiButton>
      <UiButton size="sm" variant="danger" :icon="Trash2" @click="remove">Delete</UiButton>
    </template>
  </PageHeader>
  <UiNotice v-if="isActive" tone="info">This playlist is your active music.</UiNotice>
  <UiCard>
    <div class="space-y-6">
      <div class="flex flex-wrap items-end gap-6">
        <UiField label="Name" class="w-full sm:w-72">
          <UiInput v-model="draft.name" />
        </UiField>
        <UiToggle v-model="draft.shuffle" label="Shuffle" description="Random order, no track twice in a row." />
      </div>
      <UiField label="Description" hint="What the playlist is for, e.g. the mood or the adventures it fits.">
        <UiTextarea v-model="description" :rows="3" />
      </UiField>
      <UiField label="Link" hint="A page about the playlist, such as the artist's website.">
        <UiInput v-model="linkUrl" type="url" placeholder="https://artist.example.org" />
      </UiField>
      <UiNotice v-if="!props.library.allTracks.value.length" tone="info">
        Your library has no tracks yet. Add some on the Tracks page first.
      </UiNotice>
      <MusicPlaylistEditor
        v-model="draft.track_ids"
        label="Tracks"
        hint="Played from top to bottom unless shuffle is on. Featured tracks can be added too."
        empty="No tracks yet."
        :tracks="props.library.allTracks.value"
      />
    </div>
  </UiCard>
  <UiSaveBar :dirty="isDirty" :count="changedCount" :saving="isSaving" @save="save" @discard="reset" />
</template>
