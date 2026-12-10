/**
 * The player's own music (`/api/music`, docs/specs/player_music.md): tracks (direct audio URLs),
 * profiles mapping game situations to playlists, and the playback preferences.
 */
import { apiFetch } from '@/services/http'
import type {
  ActiveMusic,
  MusicLibrary,
  MusicPreferences,
  MusicProfile,
  MusicProfileInput,
  MusicTrack,
  MusicTrackInput,
} from '@/types/playerMusic'

const BASE = '/music'

async function failure(res: Response): Promise<Error> {
  const text = await res.text()
  try {
    const body = JSON.parse(text) as { detail?: unknown }
    if (typeof body.detail === 'string') return new Error(body.detail)
  } catch {
    // Not JSON: fall back to the status line below.
  }
  return new Error(text.trim() || `Request failed (${res.status}).`)
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const json = typeof init.body === 'string'
  const res = await apiFetch(`${BASE}${path}`, { ...init, includeJson: json })
  if (!res.ok) throw await failure(res)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

const send = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) })

export const playerMusicService = {
  library: (): Promise<MusicLibrary> => call<MusicLibrary>(''),
  active: (): Promise<ActiveMusic> => call<ActiveMusic>('/active'),
  addTrack: (track: MusicTrackInput): Promise<MusicTrack> => call<MusicTrack>('/tracks', send('POST', track)),
  updateTrack: (id: string, track: MusicTrackInput): Promise<MusicTrack> =>
    call<MusicTrack>(`/tracks/${encodeURIComponent(id)}`, send('PUT', track)),
  deleteTrack: (id: string): Promise<void> => call<void>(`/tracks/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  addProfile: (profile: MusicProfileInput): Promise<MusicProfile> => call<MusicProfile>('/profiles', send('POST', profile)),
  updateProfile: (id: string, profile: MusicProfileInput): Promise<MusicProfile> =>
    call<MusicProfile>(`/profiles/${encodeURIComponent(id)}`, send('PUT', profile)),
  deleteProfile: (id: string): Promise<void> => call<void>(`/profiles/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  savePreferences: (prefs: MusicPreferences): Promise<MusicPreferences> =>
    call<MusicPreferences>('/preferences', send('PUT', prefs)),
}
