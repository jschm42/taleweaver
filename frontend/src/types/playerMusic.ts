/** The player's own music (`/api/music`, docs/specs/player_music.md). */

/** Game situations a profile can hold a playlist for (phase 1: exploring and fights). */
export type MusicSituation = 'explore' | 'combat'

/** adventure: only the adventure's music; fill: own music where the adventure has none; own: own music first. */
export type MusicMode = 'adventure' | 'fill' | 'own'

export interface MusicTrack {
  id: string
  kind: 'url'
  title: string
  artist: string | null
  url: string
}

export interface MusicTrackInput {
  title: string
  artist: string | null
  url: string
}

export interface MusicProfile {
  id: string
  name: string
  shuffle: boolean
  situations: Partial<Record<MusicSituation, string[]>>
}

export type MusicProfileInput = Omit<MusicProfile, 'id'>

export interface MusicPreferences {
  mode: MusicMode
  profile_id: string | null
}

export interface MusicLibrary {
  tracks: MusicTrack[]
  profiles: MusicProfile[]
  preferences: MusicPreferences
}

/** What the game view plays: the active profile with its tracks resolved. */
export interface ActiveMusic {
  mode: MusicMode
  profile: {
    id: string
    name: string
    shuffle: boolean
    situations: Partial<Record<MusicSituation, MusicTrack[]>>
  } | null
}

export const MUSIC_SITUATIONS: { id: MusicSituation; label: string; hint: string; empty: string }[] = [
  {
    id: 'explore',
    label: 'Exploring',
    hint: 'Plays while you explore, talk and solve puzzles.',
    empty: 'Empty: none of your music plays outside fights.',
  },
  {
    id: 'combat',
    label: 'Combat',
    hint: 'Plays while a fight is open.',
    empty: 'Empty: fights keep the current music, a little quieter.',
  },
]
