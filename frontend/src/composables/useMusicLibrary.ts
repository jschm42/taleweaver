/**
 * State of the "My music" page: the player's tracks, profiles and playback preferences
 * (docs/specs/player_music.md). Every change goes to the server first; the local copy
 * follows the server's answer.
 */
import { ref, type Ref } from 'vue'
import { playerMusicService } from '@/services/playerMusicService'
import { useToast } from '@/composables/useToast'
import type {
  MusicPreferences,
  MusicProfile,
  MusicProfileInput,
  MusicTrack,
  MusicTrackInput,
} from '@/types/playerMusic'

export const MUSIC_TRACK_LIMIT = 500
export const MUSIC_PROFILE_LIMIT = 20

export interface MusicLibraryState {
  tracks: Ref<MusicTrack[]>
  profiles: Ref<MusicProfile[]>
  preferences: Ref<MusicPreferences>
  loading: Ref<boolean>
  load: () => Promise<void>
  saveTrack: (input: MusicTrackInput, id?: string) => Promise<MusicTrack | null>
  deleteTrack: (id: string) => Promise<void>
  createProfile: (name: string) => Promise<MusicProfile | null>
  saveProfile: (id: string, input: MusicProfileInput) => Promise<MusicProfile>
  deleteProfile: (id: string) => Promise<void>
  savePreferences: (prefs: MusicPreferences) => Promise<void>
}

function message(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback
}

function replace<T extends { id: string }>(list: T[], item: T): T[] {
  return list.some((entry) => entry.id === item.id)
    ? list.map((entry) => (entry.id === item.id ? item : entry))
    : [...list, item]
}

export function useMusicLibrary(): MusicLibraryState {
  const toast = useToast()
  const tracks = ref<MusicTrack[]>([])
  const profiles = ref<MusicProfile[]>([])
  const preferences = ref<MusicPreferences>({ mode: 'fill', profile_id: null })
  const loading = ref(true)

  async function load(): Promise<void> {
    loading.value = true
    try {
      const library = await playerMusicService.library()
      tracks.value = library.tracks
      profiles.value = library.profiles
      preferences.value = library.preferences
    } catch (err) {
      toast.error(message(err, 'Failed to load your music.'))
    } finally {
      loading.value = false
    }
  }

  async function saveTrack(input: MusicTrackInput, id?: string): Promise<MusicTrack | null> {
    const saved = id ? await playerMusicService.updateTrack(id, input) : await playerMusicService.addTrack(input)
    tracks.value = replace(tracks.value, saved)
    return saved
  }

  async function deleteTrack(id: string): Promise<void> {
    try {
      await playerMusicService.deleteTrack(id)
      tracks.value = tracks.value.filter((track) => track.id !== id)
      profiles.value = profiles.value.map((profile) => ({
        ...profile,
        situations: Object.fromEntries(
          Object.entries(profile.situations).map(([key, ids]) => [key, (ids ?? []).filter((t) => t !== id)]),
        ),
      }))
    } catch (err) {
      toast.error(message(err, 'Failed to delete the track.'))
    }
  }

  async function createProfile(name: string): Promise<MusicProfile | null> {
    try {
      const created = await playerMusicService.addProfile({ name, shuffle: true, situations: {} })
      profiles.value = [...profiles.value, created]
      return created
    } catch (err) {
      toast.error(message(err, 'Failed to create the profile.'))
      return null
    }
  }

  async function saveProfile(id: string, input: MusicProfileInput): Promise<MusicProfile> {
    const saved = await playerMusicService.updateProfile(id, input)
    profiles.value = replace(profiles.value, saved)
    return saved
  }

  async function deleteProfile(id: string): Promise<void> {
    try {
      await playerMusicService.deleteProfile(id)
      profiles.value = profiles.value.filter((profile) => profile.id !== id)
      if (preferences.value.profile_id === id) preferences.value = { ...preferences.value, profile_id: null }
    } catch (err) {
      toast.error(message(err, 'Failed to delete the profile.'))
    }
  }

  async function savePreferences(prefs: MusicPreferences): Promise<void> {
    preferences.value = await playerMusicService.savePreferences(prefs)
  }

  return {
    tracks,
    profiles,
    preferences,
    loading,
    load,
    saveTrack,
    deleteTrack,
    createProfile,
    saveProfile,
    deleteProfile,
    savePreferences,
  }
}
