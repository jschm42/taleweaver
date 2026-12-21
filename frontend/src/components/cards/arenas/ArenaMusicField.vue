<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Play, Square, Upload } from 'lucide-vue-next'
import type { ArenaMusicKind, ArenaWritePayload } from '@/types/cardArenas'
import type { MusicLibrary, MusicTrack } from '@/types/playerMusic'
import { useToast } from '@/composables/useToast'
import { useTrackPreview } from '@/composables/useTrackPreview'
import { playerMusicService } from '@/services/playerMusicService'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSelect from '@/components/ui/UiSelect.vue'

/** The arena's music: nothing, one track or a playlist of "My music". */
const music = defineModel<ArenaWritePayload['music']>({ required: true })
defineProps<{ disabled: boolean }>()
const emit = defineEmits<{ busy: [busy: boolean] }>()

type Kind = 'none' | ArenaMusicKind

const KINDS: { value: Kind; label: string }[] = [
  { value: 'none', label: 'No music' },
  { value: 'track', label: 'Single track' },
  { value: 'playlist', label: 'Playlist' },
]

const toast = useToast()
const preview = useTrackPreview()
const library = ref<MusicLibrary | null>(null)
const loadError = ref('')
const kind = ref<Kind>(music.value?.kind ?? 'none')
const uploading = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)

const tracks = computed<MusicTrack[]>(() => {
  const promoted = library.value?.playlists.flatMap((playlist) => playlist.tracks ?? []) ?? []
  const all = [...(library.value?.tracks ?? []), ...promoted]
  return [...new Map(all.map((track) => [track.id, track])).values()]
})
const options = computed(() => {
  if (kind.value === 'track') {
    return tracks.value.map((track) => ({
      value: track.id,
      label: track.artist ? `${track.title} (${track.artist})` : track.title,
    }))
  }
  return (library.value?.playlists ?? []).map((playlist) => ({
    value: playlist.id,
    label: `${playlist.name}, ${playlist.track_ids.length} ${playlist.track_ids.length === 1 ? 'track' : 'tracks'}`,
  }))
})
const chosenTrack = computed(() =>
  music.value?.kind === 'track' ? (tracks.value.find((track) => track.id === music.value?.id) ?? null) : null,
)
const listening = computed(() => chosenTrack.value !== null && preview.playingUrl.value === chosenTrack.value.url)
const accept = computed(() => {
  const extensions = library.value?.uploads.extensions ?? []
  return [...extensions.map((ext) => `.${ext}`), 'audio/*'].join(',')
})
const empty = computed(() => library.value !== null && options.value.length === 0)

async function load(): Promise<void> {
  loadError.value = ''
  try {
    library.value = await playerMusicService.library()
  } catch (err: unknown) {
    loadError.value = err instanceof Error ? err.message : 'Your music could not be loaded.'
  }
}

function setKind(next: Kind): void {
  preview.stop()
  kind.value = next
  music.value = null
}

function choose(id: string | number | null): void {
  preview.stop()
  music.value = id && kind.value !== 'none' ? { kind: kind.value, id: String(id) } : null
}

async function upload(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || !library.value) return
  uploading.value = true
  emit('busy', true)
  try {
    const track = await playerMusicService.uploadTrack(file)
    library.value = { ...library.value, tracks: [...library.value.tracks, track] }
    choose(track.id)
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'The audio file could not be uploaded.')
  } finally {
    uploading.value = false
    emit('busy', false)
  }
}

onMounted(load)
</script>

<template>
  <div class="space-y-3">
    <UiSegmented
      :model-value="kind"
      :options="KINDS"
      label="Arena music"
      :disabled="disabled"
      @update:model-value="setKind"
    />
    <div v-if="loadError" class="flex flex-wrap items-center gap-3">
      <p class="wb-hint text-wb-danger">{{ loadError }}</p>
      <UiButton size="sm" @click="load">Try again</UiButton>
    </div>
    <template v-else-if="kind !== 'none'">
      <UiField v-if="!empty" :label="kind === 'track' ? 'Track' : 'Playlist'">
        <UiSelect
          :model-value="music?.id ?? ''"
          :options="options"
          :placeholder="library ? 'Choose...' : 'Loading your music...'"
          :disabled="disabled || !library"
          @update:model-value="choose"
        />
      </UiField>
      <p v-else class="wb-hint">
        {{ kind === 'track' ? 'Your music has no track yet.' : 'You have no playlist yet. Create one under "My music".' }}
      </p>
      <div v-if="kind === 'track'" class="flex flex-wrap items-center gap-3">
        <UiButton v-if="chosenTrack" size="sm" :icon="listening ? Square : Play" @click="preview.toggle(chosenTrack.url)">
          {{ listening ? 'Stop' : 'Listen' }}
        </UiButton>
        <template v-if="library?.uploads.enabled">
          <UiButton size="sm" :icon="Upload" :loading="uploading" :disabled="disabled" @click="fileInput?.click()">
            Upload audio
          </UiButton>
          <input ref="fileInput" type="file" :accept="accept" class="hidden" aria-label="Audio file" @change="upload" />
          <span class="wb-hint">Stored in "My music", at most {{ library.uploads.max_file_mb }} MB.</span>
        </template>
      </div>
      <p v-if="preview.error.value" class="wb-hint text-wb-danger">{{ preview.error.value }}</p>
    </template>
  </div>
</template>
