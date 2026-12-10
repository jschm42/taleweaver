<script setup lang="ts">
/**
 * "My music": the player's own tracks (direct audio URLs), the profiles that map game
 * situations to playlists, and how they mix with an adventure's music.
 * Routes: /music (tracks), /music/playback, /music/<profile id>. Spec: docs/specs/player_music.md.
 */
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ListMusic, Music, Plus, SlidersHorizontal } from 'lucide-vue-next'
import { usePrompt } from '@/composables/useDialogs'
import { MUSIC_PROFILE_LIMIT, useMusicLibrary } from '@/composables/useMusicLibrary'
import WorkbenchShell from '@/components/workbench/WorkbenchShell.vue'
import WorkbenchNav, { type WorkbenchNavGroup } from '@/components/workbench/WorkbenchNav.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import MusicTracksPage from '@/components/music/MusicTracksPage.vue'
import MusicPlaybackPage from '@/components/music/MusicPlaybackPage.vue'
import MusicProfilePage from '@/components/music/MusicProfilePage.vue'

const props = defineProps<{ page?: string }>()

const TRACKS = 'tracks'
const PLAYBACK = 'playback'
const NEW_PROFILE = '__new_profile__'
const router = useRouter()
const prompt = usePrompt()
const library = useMusicLibrary()

const active = computed(() => props.page || TRACKS)
const profile = computed(() => library.profiles.value.find((p) => p.id === active.value) ?? null)
const navGroups = computed<WorkbenchNavGroup[]>(() => {
  const groups: WorkbenchNavGroup[] = [
    {
      title: 'Library',
      items: [
        { id: TRACKS, label: 'Tracks', icon: Music, badge: library.tracks.value.length },
        { id: PLAYBACK, label: 'Playback', icon: SlidersHorizontal },
      ],
    },
  ]
  const profiles = library.profiles.value.map((p) => ({ id: p.id, label: p.name, icon: ListMusic }))
  if (library.profiles.value.length < MUSIC_PROFILE_LIMIT) {
    profiles.push({ id: NEW_PROFILE, label: 'New profile', icon: Plus })
  }
  groups.push({ title: 'Profiles', items: profiles })
  return groups
})

function open(id: string): void {
  if (id === NEW_PROFILE) {
    void createProfile()
    return
  }
  router.push({ name: 'music', params: { page: id === TRACKS ? '' : id } })
}

async function createProfile(): Promise<void> {
  const name = await prompt({
    title: 'New music profile',
    label: 'Name',
    placeholder: 'e.g. Fantasy',
    validate: (value) => (value.trim() ? null : 'Enter a name.'),
  })
  if (!name) return
  const created = await library.createProfile(name.trim())
  if (created) open(created.id)
}

function profileDeleted(): void {
  open(PLAYBACK)
}

onMounted(library.load)
</script>

<template>
  <WorkbenchShell
    title="My music"
    subtitle="Playlists for your adventures"
    back-label="Back to the portal"
    :page-key="active"
    @back="router.push({ name: 'portal' })"
  >
    <template #nav>
      <WorkbenchNav :groups="navGroups" :active="active" @select="open" />
    </template>

    <MusicTracksPage v-if="active === TRACKS" :library="library" />
    <MusicPlaybackPage v-else-if="active === PLAYBACK" :library="library" @create-profile="createProfile" />
    <MusicProfilePage
      v-else-if="profile"
      :key="profile.id"
      :profile="profile"
      :library="library"
      @deleted="profileDeleted"
    />
    <UiEmptyState
      v-else-if="!library.loading.value"
      :icon="ListMusic"
      title="Profile not found"
      description="It was deleted or belongs to another account."
    >
      <template #action>
        <UiButton size="sm" @click="open(PLAYBACK)">Playback settings</UiButton>
      </template>
    </UiEmptyState>
  </WorkbenchShell>
</template>
