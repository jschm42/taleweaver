/** The player's own music (`/api/music`, docs/specs/player_music.md). */

/** Game situations a profile can choose a playlist for (exploring and fights). */
export type MusicSituation = 'explore' | 'combat'

/** adventure: only the adventure's music; fill: own music where the adventure has none; own: own music first. */
export type MusicMode = 'adventure' | 'fill' | 'own'

/** url: a direct audio file or stream; upload: a file on this server. */
export type MusicTrackKind = 'url' | 'upload'

export interface MusicTrack {
  id: string
  kind: MusicTrackKind
  title: string
  artist: string | null
  /** What the browser plays (for an upload a signed link). */
  url: string
  file_size: number | null
  /** Shipped with TaleWeaver as part of a promoted playlist: never editable. */
  promoted: boolean
}

export interface MusicTrackInput {
  title: string
  artist: string | null
  url: string
}

export interface MusicPlaylist {
  id: string
  name: string
  description: string | null
  link_url: string | null
  shuffle: boolean
  track_ids: string[]
  promoted: boolean
  /** Only promoted playlists carry their tracks (the player's own tracks are in `tracks`). */
  tracks?: MusicTrack[]
}

export type MusicPlaylistInput = Pick<MusicPlaylist, 'name' | 'description' | 'link_url' | 'shuffle' | 'track_ids'>

export interface MusicProfile {
  id: string
  name: string
  /** One playlist id per situation. */
  situations: Partial<Record<MusicSituation, string>>
}

export type MusicProfileInput = Omit<MusicProfile, 'id'>

/** The active music: a profile or one playlist (at most one of both ids is set). */
export interface MusicPreferences {
  mode: MusicMode
  profile_id: string | null
  playlist_id: string | null
}

export interface MusicUploadLimits {
  enabled: boolean
  max_file_mb: number
  quota_mb: number
  extensions: string[]
}

export interface MusicLibrary {
  tracks: MusicTrack[]
  playlists: MusicPlaylist[]
  profiles: MusicProfile[]
  preferences: MusicPreferences
  uploads: MusicUploadLimits
}

/** The short lists the profile page and the in-game settings choose from. */
export interface MusicChoices {
  preferences: MusicPreferences
  profiles: { id: string; name: string }[]
  playlists: { id: string; name: string; promoted: boolean }[]
}

/** One situation's playlist in the game view. */
export interface ActiveSituation {
  playlist_id: string
  name: string
  shuffle: boolean
  tracks: MusicTrack[]
}

/** What the game view plays. */
export interface ActiveMusic {
  mode: MusicMode
  source: { kind: 'profile' | 'playlist'; id: string; name: string } | null
  situations: Partial<Record<MusicSituation, ActiveSituation>>
}

export const MUSIC_SITUATIONS: { id: MusicSituation; label: string; hint: string; empty: string }[] = [
  {
    id: 'explore',
    label: 'Exploring',
    hint: 'Plays while you explore, talk and solve puzzles.',
    empty: 'None: nothing of yours plays outside fights.',
  },
  {
    id: 'combat',
    label: 'Combat',
    hint: 'Plays while a fight is open.',
    empty: 'None: fights keep the current music, a little quieter.',
  },
]

/** Fired on `window` when the player changed the active music (e.g. in the in-game settings). */
export const PLAYER_MUSIC_CHANGED_EVENT = 'tw:player-music-changed'

/** A short label for where a track comes from. */
export function trackSourceLabel(track: Pick<MusicTrack, 'kind'>): string {
  return track.kind === 'upload' ? 'Upload' : 'Stream'
}
