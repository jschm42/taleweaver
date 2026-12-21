/**
 * The active music as one choice: a profile (a playlist per situation) or a single playlist.
 * Shared by the "My music" Playback page, the portal profile and the in-game settings.
 */
import type { MusicPreferences } from '@/types/playerMusic'

export interface ChoiceOption {
  value: string
  label: string
}

interface Named {
  id: string
  name: string
  promoted?: boolean
}

/** Select options: profiles first, then playlists (promoted ones marked). */
export function musicChoiceOptions(profiles: Named[], playlists: Named[]): ChoiceOption[] {
  return [
    ...profiles.map((p) => ({ value: `profile:${p.id}`, label: `Profile: ${p.name}` })),
    ...playlists.map((p) => ({
      value: `playlist:${p.id}`,
      label: `Playlist: ${p.name}${p.promoted ? ' (featured)' : ''}`,
    })),
  ]
}

/** The select value of the current preferences ('' when nothing is chosen). */
export function choiceValue(prefs: Pick<MusicPreferences, 'profile_id' | 'playlist_id'>): string {
  if (prefs.profile_id) return `profile:${prefs.profile_id}`
  if (prefs.playlist_id) return `playlist:${prefs.playlist_id}`
  return ''
}

/** Preferences with the choice of a select value applied. */
export function withChoice<T extends MusicPreferences>(prefs: T, value: string | number | null): T {
  const [kind, id] = String(value ?? '').split(':', 2)
  return {
    ...prefs,
    profile_id: kind === 'profile' && id ? id : null,
    playlist_id: kind === 'playlist' && id ? id : null,
  }
}
