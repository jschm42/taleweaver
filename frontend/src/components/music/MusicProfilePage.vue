<script setup lang="ts">
/** One music profile: its name and the playlist for each game situation. */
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
import UiSelect from '@/components/ui/UiSelect.vue'

const props = defineProps<{ profile: MusicProfile; library: MusicLibraryState }>()
const emit = defineEmits<{ deleted: [] }>()

const confirm = useConfirm()
const toast = useToast()
const { draft, isDirty, changedCount, isSaving, reset, commit } = useDraft<MusicProfile>(() => props.profile)
useUnsavedGuard(isDirty)

const isActive = computed(() => props.library.preferences.value.profile_id === props.profile.id)

const playlistOptions = computed(() =>
  props.library.playlists.value.map((p) => ({ value: p.id, label: p.promoted ? `${p.name} (featured)` : p.name })),
)

function playlist(situation: MusicSituation) {
  return computed({
    get: (): string => draft.value.situations[situation] ?? '',
    set: (id: string | number | null) => {
      const next = { ...draft.value.situations }
      if (id) next[situation] = String(id)
      else delete next[situation]
      draft.value.situations = next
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
    const { name, situations } = draft.value
    if (await commit(() => props.library.saveProfile(props.profile.id, { name, situations }))) {
      toast.success('Profile saved.')
    }
  } catch (err) {
    toast.error(err instanceof Error && err.message ? err.message : 'Failed to save the profile.')
  }
}

async function remove(): Promise<void> {
  const ok = await confirm({
    title: 'Delete profile?',
    message: `"${props.profile.name}" is deleted. Its playlists stay.`,
    confirmLabel: 'Delete',
    danger: true,
  })
  if (!ok) return
  await props.library.deleteProfile(props.profile.id)
  emit('deleted')
}
</script>

<template>
  <PageHeader :title="props.profile.name" description="A playlist for each game situation, played in your adventures.">
    <template #actions>
      <UiButton size="sm" variant="danger" :icon="Trash2" @click="remove">Delete</UiButton>
    </template>
  </PageHeader>
  <UiNotice v-if="!isActive" tone="info">This profile is not active. Choose it on the Playback page to hear it.</UiNotice>
  <UiCard>
    <div class="space-y-6">
      <UiField label="Name" class="w-full sm:w-72">
        <UiInput v-model="draft.name" />
      </UiField>
      <UiNotice v-if="!playlistOptions.length" tone="info">
        You have no playlists yet. Create one in the Playlists group first.
      </UiNotice>
      <UiField
        v-for="situation in MUSIC_SITUATIONS"
        :key="situation.id"
        :label="situation.label"
        :hint="playlists[situation.id].value ? situation.hint : situation.empty"
      >
        <UiSelect
          v-model="playlists[situation.id].value"
          :options="playlistOptions"
          placeholder="None"
          class="w-full sm:w-80"
        />
      </UiField>
    </div>
  </UiCard>
  <UiSaveBar :dirty="isDirty" :count="changedCount" :saving="isSaving" @save="save" @discard="reset" />
</template>
