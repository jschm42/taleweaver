<script setup lang="ts">
/** Add or edit one track: a title, an optional artist and a direct audio or stream URL. */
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
  'A link the browser can play directly: an .mp3/.ogg file, an Icecast stream or a stream link of a ' +
  'self-hosted server such as Navidrome or Jellyfin. YouTube and Spotify pages do not work. ' +
  'Use https://; http:// only works for localhost.'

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

const canSave = computed(() => Boolean(title.value.trim() && url.value.trim()))

async function submit(): Promise<void> {
  if (!canSave.value) return
  saving.value = true
  error.value = ''
  try {
    await props.save({ title: title.value, artist: artist.value || null, url: url.value.trim() }, props.track?.id)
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
      <UiField label="Audio URL" required :info="URL_INFO">
        <div class="flex gap-2">
          <UiInput v-model="url" type="url" placeholder="https://music.example.org/rest/stream?id=..." class="flex-1" />
          <UiButton
            :icon="preview.playingUrl.value ? Square : Play"
            :disabled="!url.trim()"
            @click="preview.toggle(url.trim())"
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
