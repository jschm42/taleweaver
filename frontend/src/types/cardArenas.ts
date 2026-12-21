/** Talewyrd arenas (`/api/cards/arenas`): design, background and music of a duel. */
import type { MusicTrack } from '@/types/playerMusic'
import type { SkinId } from '@/skins/skinRegistry'
import type { DeckArtQuality } from '@/types/cards'

export type ArenaMusicKind = 'track' | 'playlist'

/** The music an arena plays, resolved from "My music". */
export interface ArenaMusic {
  kind: ArenaMusicKind
  id: string
  name: string
  shuffle: boolean
  tracks: MusicTrack[]
}

export interface DuelArena {
  id: string
  name: string
  style: SkinId
  image_url: string | null
  image_prompt: string
  /** Null: silent, or the chosen music was deleted. */
  music: ArenaMusic | null
}

/** An arena shipped with the server; importing it makes a copy of the player's own. */
export interface DefaultArena {
  key: string
  name: string
  style: SkinId
  /** A small data URL. */
  image_url: string | null
  /** Name of its track or playlist, which is added to "My music" on import. */
  music: string | null
}

export interface ArenaWritePayload {
  name: string
  style: SkinId
  music: { kind: ArenaMusicKind; id: string } | null
  image_prompt: string
  /** A draft to keep as background; without one the stored image stays unless removed. */
  image_draft_url: string | null
  remove_image: boolean
}

export interface ArenaImageSubject {
  name: string
  style: SkinId
  image_prompt: string
}

export interface ArenaImageDraftPayload extends ArenaImageSubject {
  image_style: string | null
  quality: DeckArtQuality
}
