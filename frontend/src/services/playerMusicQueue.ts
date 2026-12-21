/**
 * Pure decisions of the player's own music (docs/specs/player_music.md): which playlist a
 * situation uses, whether it may play over the adventure's audio, and the playlist order.
 */
import type { AudioSnapshot } from '@/types'
import type { ActiveMusic, MusicSituation, MusicTrack } from '@/types/playerMusic'

/** Load errors in a row after which a playlist is given up, however long it is. */
const MAX_CONSECUTIVE_ERRORS = 3

/** True when a playlist cannot play: every track of a short one, or several in a row, failed. */
export function shouldGiveUp(errorsInRow: number, trackCount: number): boolean {
  return errorsInRow >= Math.min(MAX_CONSECUTIVE_ERRORS, trackCount)
}

/** The situation whose playlist plays now. */
export interface PlaylistChoice {
  situation: MusicSituation
  tracks: MusicTrack[]
  shuffle: boolean
}

/**
 * The tracks to play now, or null when the adventure's audio (or its silence) stays.
 * A script track and a deliberate script silence always win (tw.audio). Situations in
 * `gaveUp` count as having no playlist (their tracks could not be loaded).
 */
export function playlistFor(
  active: ActiveMusic | null,
  base: AudioSnapshot | null,
  inCombat: boolean,
  gaveUp: Partial<Record<MusicSituation, boolean>> = {},
): PlaylistChoice | null {
  if (!active?.source || active.mode === 'adventure') return null
  if (base?.now?.source === 'script' || base?.silenced) return null
  const combat = gaveUp.combat ? undefined : active.situations.combat
  // An own combat playlist plays in fights in both modes; it replaces the ducked scene track.
  if (inCombat && combat?.tracks.length) return { situation: 'combat', tracks: combat.tracks, shuffle: combat.shuffle }
  const explore = gaveUp.explore ? undefined : active.situations.explore
  if (!explore?.tracks.length) return null
  if (active.mode === 'fill' && base?.now) return null
  return { situation: 'explore', tracks: explore.tracks, shuffle: explore.shuffle }
}

/** A shuffled copy of `ids` that does not start with `avoid` (when it can). */
export function shuffled(ids: string[], avoid: string | null, random: () => number = Math.random): string[] {
  const order = [...ids]
  for (let i = order.length - 1; i > 0; i -= 1) {
    const j = Math.floor(random() * (i + 1))
    ;[order[i], order[j]] = [order[j], order[i]]
  }
  if (order.length > 1 && order[0] === avoid) order.push(order.shift() as string)
  return order
}

/** Playback position of one situation's playlist. */
export class PlaylistCursor {
  private order: string[] = []
  private index = 0
  private signature = ''

  constructor(private readonly random: () => number = Math.random) {}

  /** The track to play; rebuilds the order when the playlist itself changed. */
  current(tracks: MusicTrack[], shuffle: boolean): MusicTrack | null {
    const ids = tracks.map((track) => track.id)
    const signature = `${shuffle}|${ids.join(',')}`
    if (signature !== this.signature) {
      this.signature = signature
      this.order = shuffle ? shuffled(ids, null, this.random) : ids
      this.index = 0
    }
    const id = this.order[this.index]
    return tracks.find((track) => track.id === id) ?? null
  }

  /** Move to the next track; a new shuffled round never starts with the track just played. */
  advance(shuffle: boolean): void {
    const last = this.order[this.index] ?? null
    this.index += 1
    if (this.index < this.order.length) return
    this.index = 0
    if (shuffle) this.order = shuffled(this.order, last, this.random)
  }
}

const CREDENTIAL_PARAMS = /([?&](?:p|t|s|u|token|api_key|apikey|password|pass|auth|key)=)[^&#]*/gi

/** A track URL for display: user info and credential-like query values replaced by ***. */
export function maskTrackUrl(url: string): string {
  return url.replace(/^([a-z]+:\/\/)[^/@]*@/i, '$1***@').replace(CREDENTIAL_PARAMS, '$1***')
}
