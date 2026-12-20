/**
 * State of the "My music" page: the player's tracks, playlists (own and promoted), profiles and
 * playback preferences (docs/specs/player_music.md). Every change goes to the server first; the
 * local copy follows the server's answer.
 */
import { computed, ref, type ComputedRef, type Ref } from 'vue'
import { playerMusicService } from '@/services/playerMusicService'
import { useToast } from '@/composables/useToast'
import {
  PLAYER_MUSIC_CHANGED_EVENT,
  type MusicLibrary,
  type MusicPlaylist,
  type MusicPlaylistInput,
  type MusicPreferences,
  type MusicProfile,
  type MusicProfileInput,
  type MusicTrack,
  type MusicTrackInput,
  type MusicUploadLimits,
} from '@/types/playerMusic'

export const MUSIC_TRACK_LIMIT = 500
export const MUSIC_PROFILE_LIMIT = 20
export const MUSIC_PLAYLIST_LIMIT = 50

export interface MusicLibraryState {
  tracks: Ref<MusicTrack[]>
  playlists: Ref<MusicPlaylist[]>
  ownPlaylists: ComputedRef<MusicPlaylist[]>
  promotedPlaylists: ComputedRef<MusicPlaylist[]>
  /** The player's tracks and every promoted track: what a playlist can hold. */
  allTracks: ComputedRef<MusicTrack[]>
  profiles: Ref<MusicProfile[]>
  preferences: Ref<MusicPreferences>
  uploads: Ref<MusicUploadLimits>
  providers: Ref<MusicLibrary['providers']>
  loading: Ref<boolean>
  load: () => Promise<void>
  saveTrack: (input: MusicTrackInput, id?: string) => Promise<MusicTrack | null>
  uploadTrack: (file: File) => Promise<MusicTrack | null>
  deleteTrack: (id: string) => Promise<void>
  createPlaylist: (name: string) => Promise<MusicPlaylist | null>
  savePlaylist: (id: string, input: MusicPlaylistInput) => Promise<MusicPlaylist>
  deletePlaylist: (id: string) => Promise<void>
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

const NO_CHOICE: MusicPreferences = { mode: 'fill', profile_id: null, playlist_id: null }

export function useMusicLibrary(): MusicLibraryState {
  const toast = useToast()
  const tracks = ref<MusicTrack[]>([])
  const playlists = ref<MusicPlaylist[]>([])
  const profiles = ref<MusicProfile[]>([])
  const preferences = ref<MusicPreferences>({ ...NO_CHOICE })
  const uploads = ref<MusicUploadLimits>({ enabled: false, max_file_mb: 0, quota_mb: 0, extensions: [] })
  const providers = ref<MusicLibrary['providers']>([])
  const loading = ref(true)

  const ownPlaylists = computed(() => playlists.value.filter((p) => !p.promoted))
  const promotedPlaylists = computed(() => playlists.value.filter((p) => p.promoted))
  const allTracks = computed(() => {
    const promoted = promotedPlaylists.value.flatMap((p) => p.tracks ?? [])
    const unique = new Map([...tracks.value, ...promoted].map((track) => [track.id, track]))
    return [...unique.values()]
  })

  async function load(): Promise<void> {
    loading.value = true
    try {
      const library = await playerMusicService.library()
      tracks.value = library.tracks
      playlists.value = library.playlists
      profiles.value = library.profiles
      preferences.value = library.preferences
      uploads.value = library.uploads
      providers.value = library.providers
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

  async function uploadTrack(file: File): Promise<MusicTrack | null> {
    try {
      const saved = await playerMusicService.uploadTrack(file)
      tracks.value = [...tracks.value, saved]
      return saved
    } catch (err) {
      toast.error(message(err, `Failed to upload ${file.name}.`))
      return null
    }
  }

  async function deleteTrack(id: string): Promise<void> {
    try {
      await playerMusicService.deleteTrack(id)
      tracks.value = tracks.value.filter((track) => track.id !== id)
      playlists.value = playlists.value.map((playlist) =>
        playlist.promoted ? playlist : { ...playlist, track_ids: playlist.track_ids.filter((t) => t !== id) },
      )
    } catch (err) {
      toast.error(message(err, 'Failed to delete the track.'))
    }
  }

  async function createPlaylist(name: string): Promise<MusicPlaylist | null> {
    try {
      const created = await playerMusicService.addPlaylist({
        name,
        description: null,
        link_url: null,
        shuffle: true,
        track_ids: [],
      })
      playlists.value = [...playlists.value, created]
      return created
    } catch (err) {
      toast.error(message(err, 'Failed to create the playlist.'))
      return null
    }
  }

  async function savePlaylist(id: string, input: MusicPlaylistInput): Promise<MusicPlaylist> {
    const saved = await playerMusicService.updatePlaylist(id, input)
    playlists.value = replace(playlists.value, saved)
    return saved
  }

  async function deletePlaylist(id: string): Promise<void> {
    try {
      await playerMusicService.deletePlaylist(id)
      playlists.value = playlists.value.filter((playlist) => playlist.id !== id)
      profiles.value = profiles.value.map((profile) => ({
        ...profile,
        situations: Object.fromEntries(Object.entries(profile.situations).filter(([, pid]) => pid !== id)),
      }))
      if (preferences.value.playlist_id === id) preferences.value = { ...preferences.value, playlist_id: null }
    } catch (err) {
      toast.error(message(err, 'Failed to delete the playlist.'))
    }
  }

  async function createProfile(name: string): Promise<MusicProfile | null> {
    try {
      const created = await playerMusicService.addProfile({ name, situations: {} })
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
    window.dispatchEvent(new CustomEvent(PLAYER_MUSIC_CHANGED_EVENT))
  }

  return {
    tracks,
    playlists,
    ownPlaylists,
    promotedPlaylists,
    allTracks,
    profiles,
    preferences,
    uploads,
    providers,
    loading,
    load,
    saveTrack,
    uploadTrack,
    deleteTrack,
    createPlaylist,
    savePlaylist,
    deletePlaylist,
    createProfile,
    saveProfile,
    deleteProfile,
    savePreferences,
  }
}
