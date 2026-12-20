<script setup lang="ts">
/** A featured playlist shipped with TaleWeaver: listen in, open its link, play it. It cannot be changed. */
import { computed } from 'vue'
import { ExternalLink, Lock, Pause, Play } from 'lucide-vue-next'
import { trackSourceLabel, type MusicPlaylist } from '@/types/playerMusic'
import type { MusicLibraryState } from '@/composables/useMusicLibrary'
import { useToast } from '@/composables/useToast'
import { useTrackPreview } from '@/composables/useTrackPreview'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiNotice from '@/components/ui/UiNotice.vue'

const props = defineProps<{ playlist: MusicPlaylist; library: MusicLibraryState }>()

const toast = useToast()
const preview = useTrackPreview()
const tracks = computed(() => props.playlist.tracks ?? [])
const isActive = computed(() => props.library.preferences.value.playlist_id === props.playlist.id)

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
</script>

<template>
  <PageHeader :title="props.playlist.name" description="A featured playlist that comes with TaleWeaver.">
    <template #actions>
      <UiButton v-if="!isActive" size="sm" variant="primary" :icon="Play" @click="playEverywhere">
        Play in adventures
      </UiButton>
    </template>
  </PageHeader>
  <UiNotice v-if="isActive" tone="info">This playlist is your active music.</UiNotice>
  <UiCard>
    <div class="space-y-4">
      <div class="flex flex-wrap items-center gap-2">
        <UiBadge><Lock class="mr-1 inline h-3 w-3" aria-hidden="true" />Featured</UiBadge>
        <a
          v-if="props.playlist.link_url"
          :href="props.playlist.link_url"
          target="_blank"
          rel="noopener noreferrer"
          class="wb-body inline-flex items-center gap-1 text-wb-accent-text"
        >
          <ExternalLink class="h-4 w-4" aria-hidden="true" />{{ props.playlist.link_url }}
        </a>
      </div>
      <p v-if="props.playlist.description" class="wb-body whitespace-pre-line">{{ props.playlist.description }}</p>
      <p class="wb-hint">You can play it, choose it in a profile and add its tracks to your own playlists.</p>
      <UiNotice v-if="preview.error.value" tone="warn">{{ preview.error.value }}</UiNotice>
      <UiEmptyState v-if="!tracks.length" :icon="Lock" title="No tracks yet" description="Check back later." />
      <ol v-else class="divide-y divide-wb-line rounded-md border border-wb-line">
        <li v-for="(track, index) in tracks" :key="track.id" class="flex items-center gap-3 px-3 py-2">
          <span class="wb-hint w-6 text-right">{{ index + 1 }}</span>
          <UiIconButton
            :icon="preview.playingUrl.value === track.url ? Pause : Play"
            :label="preview.playingUrl.value === track.url ? 'Stop' : `Listen to ${track.title}`"
            size="sm"
            @click="preview.toggle(track.url)"
          />
          <span class="wb-body min-w-0 flex-1 truncate">
            {{ track.title }}<span v-if="track.artist" class="text-wb-muted"> · {{ track.artist }}</span>
          </span>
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
        </li>
      </ol>
    </div>
  </UiCard>
</template>
