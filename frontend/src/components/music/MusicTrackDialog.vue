<script setup lang="ts">
/**
 * Add or edit one track: a title, an optional artist and a link: a direct audio or stream URL.
 * An uploaded track keeps its file; only title and artist change.
 */
import { computed, ref, watch } from 'vue'
import { Play, Square } from 'lucide-vue-next'
import type { MusicTrack, MusicTrackInput } from '@/types/playerMusic'
import { useTrackPreview } from '@/composables/useTrackPreview'
import UiModal from '@/components/ui/UiModal.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiNotice from '@/components/ui/UiNotice.vue'

const open = defineModel<boolean>('open', { default: false })
const props = defineProps<{ track: MusicTrack | null; save: (input: MusicTrackInput, id?: string) => Promise<unknown> }>()

const URL_INFO =
  'A link the browser can play directly: an .mp3/.ogg file, an Icecast stream or a stream link of a self-hosted server such as ' +
  'Navidrome or Jellyfin. Song pages (YouTube, Spotify, Suno) do not work: download the song and upload the file ' +
  'instead. Use https://; http:// only works for localhost.'

const title = ref('')
const artist = ref('')
const url = ref('')
const error = ref('')
const saving = ref(false)
const preview = useTrackPreview()

watch(
  () => [open.value, props.track] as const,
  ([isOpen, track]) => {
    if (!isOpen) {
      preview.stop()
      return
    }
    title.value = track?.title ?? ''
    artist.value = track?.artist ?? ''
    url.value = track?.url ?? ''
    error.value = ''
  },
  { immediate: true },
)

const isUpload = computed(() => props.track?.kind === 'upload')
const previewUrl = computed(() => (isUpload.value ? (props.track?.url ?? '') : url.value.trim()))
const canSave = computed(() => Boolean(title.value.trim() && (isUpload.value || url.value.trim())))

async function submit(): Promise<void> {
  if (!canSave.value) return
  saving.value = true
  error.value = ''
  try {
    const link = isUpload.value ? '' : url.value.trim()
    await props.save({ title: title.value, artist: artist.value || null, url: link }, props.track?.id)
    open.value = false
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Failed to save the track.'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <UiModal v-model:open="open" :title="props.track ? 'Edit track' : 'Add track'" :persistent="saving">
    <form class="space-y-4" @submit.prevent="submit">
      <UiField v-if="!isUpload" label="Link" required :info="URL_INFO">
        <div class="flex gap-2">
          <UiInput v-model="url" type="url" placeholder="https://music.example.org/a.mp3" class="flex-1" />
          <UiButton
            :icon="preview.playingUrl.value ? Square : Play"
            :disabled="!previewUrl"
            @click="preview.toggle(previewUrl)"
          >
            {{ preview.playingUrl.value ? 'Stop' : 'Listen' }}
          </UiButton>
        </div>
      </UiField>
      <UiField label="Title" required>
        <UiInput v-model="title" placeholder="e.g. Misty forest" />
      </UiField>
      <UiField label="Artist">
        <UiInput v-model="artist" />
      </UiField>
      <UiNotice v-if="preview.error.value" tone="warn">{{ preview.error.value }}</UiNotice>
      <UiNotice v-if="error" tone="danger">{{ error }}</UiNotice>
      <div class="flex justify-end gap-2">
        <UiButton variant="ghost" :disabled="saving" @click="open = false">Cancel</UiButton>
        <UiButton type="submit" variant="primary" :loading="saving" :disabled="!canSave">Save</UiButton>
      </div>
    </form>
  </UiModal>
</template>
