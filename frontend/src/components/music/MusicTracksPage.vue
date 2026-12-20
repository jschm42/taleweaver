<script setup lang="ts">
/** All tracks of the player: add links (streams, Suno songs), upload files, edit, listen, delete. */
import { computed, ref } from 'vue'
import { ExternalLink, Music, Pencil, Play, Plus, Square, Trash2, Upload } from 'lucide-vue-next'
import { trackSourceLabel, type MusicTrack } from '@/types/playerMusic'
import { MUSIC_TRACK_LIMIT, type MusicLibraryState } from '@/composables/useMusicLibrary'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { useTrackPreview } from '@/composables/useTrackPreview'
import { maskTrackUrl } from '@/services/playerMusicQueue'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import MusicTrackDialog from './MusicTrackDialog.vue'

const props = defineProps<{ library: MusicLibraryState }>()

const confirm = useConfirm()
const toast = useToast()
const preview = useTrackPreview()
const dialogOpen = ref(false)
const editing = ref<MusicTrack | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const uploading = ref(0)

const full = computed(() => props.library.tracks.value.length >= MUSIC_TRACK_LIMIT)
const uploads = computed(() => props.library.uploads.value)
const usedMb = computed(() => {
  const bytes = props.library.tracks.value.reduce((sum, track) => sum + (track.file_size ?? 0), 0)
  return Math.round((bytes / (1024 * 1024)) * 10) / 10
})
const accept = computed(() => uploads.value.extensions.map((ext) => `.${ext}`).join(',') + ',audio/*')

function add(): void {
  editing.value = null
  dialogOpen.value = true
}

function edit(track: MusicTrack): void {
  editing.value = track
  dialogOpen.value = true
}

function chooseFiles(): void {
  fileInput.value?.click()
}

async function onFiles(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  let added = 0
  for (const file of files) {
    uploading.value += 1
    if (await props.library.uploadTrack(file)) added += 1
    uploading.value -= 1
  }
  if (added) toast.success(added === 1 ? 'Track uploaded.' : `${added} tracks uploaded.`)
}

function detail(track: MusicTrack): string {
  if (track.kind === 'upload') return track.file_size ? `${(track.file_size / (1024 * 1024)).toFixed(1)} MB` : 'Uploaded file'
  return maskTrackUrl(track.source_url ?? track.url)
}

async function remove(track: MusicTrack): Promise<void> {
  const ok = await confirm({
    title: 'Delete track?',
    message:
      track.kind === 'upload'
        ? `"${track.title}" and its uploaded file are deleted and removed from every playlist.`
        : `"${track.title}" is removed from your library and from every playlist.`,
    confirmLabel: 'Delete',
    danger: true,
  })
  if (!ok) return
  if (preview.playingUrl.value === track.url) preview.stop()
  await props.library.deleteTrack(track.id)
}
</script>

<template>
  <PageHeader title="Tracks" description="Stream links, Suno songs and your own audio files, to put into playlists.">
    <template #actions>
      <UiButton
        v-if="uploads.enabled"
        size="sm"
        :icon="Upload"
        :loading="uploading > 0"
        :disabled="full"
        @click="chooseFiles"
      >
        Upload files
      </UiButton>
      <UiButton size="sm" variant="primary" :icon="Plus" :disabled="full" @click="add">Add link</UiButton>
      <input ref="fileInput" type="file" multiple class="hidden" :accept="accept" @change="onFiles" />
    </template>
  </PageHeader>
  <div v-if="props.library.loading.value" class="flex justify-center py-12"><UiSpinner /></div>
  <UiEmptyState
    v-else-if="!props.library.tracks.value.length"
    :icon="Music"
    title="No tracks yet"
    description="Add a Suno song link or a music stream, or upload audio files. Then put them into a playlist."
  >
    <template #action>
      <UiButton size="sm" variant="primary" :icon="Plus" @click="add">Add link</UiButton>
    </template>
  </UiEmptyState>
  <template v-else>
    <UiNotice v-if="preview.error.value" tone="warn">{{ preview.error.value }}</UiNotice>
    <UiCard :padded="false">
      <ul class="divide-y divide-wb-line">
        <li v-for="track in props.library.tracks.value" :key="track.id" class="flex items-center gap-3 px-4 py-3">
          <UiIconButton
            :icon="preview.playingUrl.value === track.url ? Square : Play"
            :label="preview.playingUrl.value === track.url ? 'Stop' : `Listen to ${track.title}`"
            @click="preview.toggle(track.url)"
          />
          <div class="min-w-0 flex-1">
            <p class="wb-body truncate">
              {{ track.title }}<span v-if="track.artist" class="text-wb-muted"> · {{ track.artist }}</span>
            </p>
            <p class="wb-hint truncate">{{ detail(track) }}</p>
          </div>
          <UiBadge>{{ trackSourceLabel(track, props.library.providers.value) }}</UiBadge>
          <a
            v-if="track.source_url"
            :href="track.source_url"
            target="_blank"
            rel="noopener noreferrer"
            class="wb-hint inline-flex items-center"
            :aria-label="`Open ${track.title} on ${trackSourceLabel(track, props.library.providers.value)}`"
          >
            <ExternalLink class="h-4 w-4" />
          </a>
          <UiIconButton :icon="Pencil" :label="`Edit ${track.title}`" @click="edit(track)" />
          <UiIconButton :icon="Trash2" :label="`Delete ${track.title}`" variant="danger" @click="remove(track)" />
        </li>
      </ul>
    </UiCard>
    <p v-if="uploads.enabled" class="wb-hint">
      Uploads: {{ usedMb }} of {{ uploads.quota_mb }} MB used, at most {{ uploads.max_file_mb }} MB per file
      ({{ uploads.extensions.join(', ') }}). Only you can play your uploaded files.
    </p>
  </template>
  <MusicTrackDialog v-model:open="dialogOpen" :track="editing" :save="props.library.saveTrack" />
</template>
