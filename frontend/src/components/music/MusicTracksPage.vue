<script setup lang="ts">
/** All tracks of the player: add, edit, listen into and delete direct audio URLs. */
import { ref } from 'vue'
import { Music, Pencil, Play, Plus, Square, Trash2 } from 'lucide-vue-next'
import type { MusicTrack } from '@/types/playerMusic'
import { MUSIC_TRACK_LIMIT, type MusicLibraryState } from '@/composables/useMusicLibrary'
import { useConfirm } from '@/composables/useDialogs'
import { useTrackPreview } from '@/composables/useTrackPreview'
import { maskTrackUrl } from '@/services/playerMusicQueue'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import MusicTrackDialog from './MusicTrackDialog.vue'

const props = defineProps<{ library: MusicLibraryState }>()

const confirm = useConfirm()
const preview = useTrackPreview()
const dialogOpen = ref(false)
const editing = ref<MusicTrack | null>(null)

function add(): void {
  editing.value = null
  dialogOpen.value = true
}

function edit(track: MusicTrack): void {
  editing.value = track
  dialogOpen.value = true
}

async function remove(track: MusicTrack): Promise<void> {
  const ok = await confirm({
    title: 'Delete track?',
    message: `"${track.title}" is removed from your library and from every profile.`,
    confirmLabel: 'Delete',
    danger: true,
  })
  if (!ok) return
  if (preview.playingUrl.value === track.url) preview.stop()
  await props.library.deleteTrack(track.id)
}
</script>

<template>
  <PageHeader title="Tracks" description="Direct audio or stream links your browser plays during adventures.">
    <template #actions>
      <UiButton
        size="sm"
        variant="primary"
        :icon="Plus"
        :disabled="props.library.tracks.value.length >= MUSIC_TRACK_LIMIT"
        @click="add"
      >
        Add track
      </UiButton>
    </template>
  </PageHeader>
  <div v-if="props.library.loading.value" class="flex justify-center py-12"><UiSpinner /></div>
  <UiEmptyState
    v-else-if="!props.library.tracks.value.length"
    :icon="Music"
    title="No tracks yet"
    description="Add links to music files or streams, then put them into a profile."
  >
    <template #action>
      <UiButton size="sm" variant="primary" :icon="Plus" @click="add">Add track</UiButton>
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
            <p class="wb-hint truncate">{{ maskTrackUrl(track.url) }}</p>
          </div>
          <UiIconButton :icon="Pencil" :label="`Edit ${track.title}`" @click="edit(track)" />
          <UiIconButton :icon="Trash2" :label="`Delete ${track.title}`" variant="danger" @click="remove(track)" />
        </li>
      </ul>
    </UiCard>
  </template>
  <MusicTrackDialog v-model:open="dialogOpen" :track="editing" :save="props.library.saveTrack" />
</template>
