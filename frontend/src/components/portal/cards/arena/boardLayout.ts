/** Positions and sizes of the duel board. Pure math, so it can be tested without PixiJS. */

export interface Size {
  w: number
  h: number
}

/** A rectangle given by its center, as the arena places its widgets. */
export interface CenteredBox extends Size {
  x: number
  y: number
}

export interface BoardLayout {
  card: Size
  /** Center x of the three paths. */
  columns: number[]
  rows: { opponent: number; player: number }
  portrait: Size
  /** Hero status, drawn on the lower part of the portrait tile (beside it on narrow boards). */
  crest: { opponent: CenteredBox; player: CenteredBox }
}

const CARD_RATIO = 0.67
const EDGE = 8
const COL_GAP = 12
const MAX_COL_GAP = 40
/** Space between the two card rows; holds the path names. */
const ROW_GAP = 22
const MAX_CARD_H = 300
const MIN_CARD_H = 96
const CREST_H = 70
/** Extra row of the opponent's status for its dice. */
export const DICE_ROW_H = 32
const MIN_TILE_W = 168
const MAX_TILE_W = 280
/** Height of the hero strips above and below the cards on narrow boards. */
const STRIP_H = CREST_H + 12
const OPPONENT_CREST_H = CREST_H + DICE_ROW_H

const clamp = (value: number, min: number, max: number): number => Math.max(min, Math.min(max, value))

function cardHeight(freeWidth: number, freeHeight: number): number {
  const byWidth = (freeWidth - 2 * COL_GAP) / 3 / CARD_RATIO
  return Math.round(clamp(Math.min(byWidth, (freeHeight - ROW_GAP) / 2), MIN_CARD_H, MAX_CARD_H))
}

/** Wide board: the hero tiles stand beside the cards, which use the full height. */
function besideLayout(width: number, height: number, cardH: number): BoardLayout {
  const card = { w: Math.round(cardH * CARD_RATIO), h: cardH }
  const side = (width - 3 * card.w - 2 * COL_GAP) / 2 - COL_GAP
  const tileW = Math.round(clamp(side, MIN_TILE_W, MAX_TILE_W))
  const gap = COL_GAP + clamp(side - tileW, 0, MAX_COL_GAP - COL_GAP)
  const portrait = { w: tileW, h: Math.round(Math.min(height * 0.82, tileW * 1.35)) }
  const crestW = tileW - 2 * EDGE
  return {
    card,
    columns: [-1, 0, 1].map((i) => width / 2 + i * (card.w + gap)),
    rows: { opponent: height / 2 - (cardH + ROW_GAP) / 2, player: height / 2 + (cardH + ROW_GAP) / 2 },
    portrait,
    crest: {
      opponent: { x: width - tileW / 2, y: portrait.h - OPPONENT_CREST_H / 2, w: crestW, h: OPPONENT_CREST_H },
      player: { x: tileW / 2, y: height - EDGE - CREST_H / 2, w: crestW, h: CREST_H },
    },
  }
}

/** Narrow board: portrait and status share a strip above and below the cards. */
function stackedLayout(width: number, height: number, cardH: number): BoardLayout {
  const card = { w: Math.round(cardH * CARD_RATIO), h: cardH }
  const gap = clamp((width - 2 * EDGE - 3 * card.w) / 2, 4, MAX_COL_GAP)
  const portrait = { w: Math.round(clamp(width * 0.28, 84, 120)), h: STRIP_H + 14 }
  // The opponent's strip is taller by its dice row, so the cards sit lower by half of it.
  const middle = (height + DICE_ROW_H) / 2
  const crestW = Math.min(300, width - portrait.w - EDGE)
  const crestX = portrait.w - EDGE + crestW / 2
  return {
    card,
    columns: [-1, 0, 1].map((i) => width / 2 + i * (card.w + gap)),
    rows: { opponent: middle - (cardH + ROW_GAP) / 2, player: middle + (cardH + ROW_GAP) / 2 },
    portrait,
    crest: {
      opponent: { x: width - crestX, y: EDGE - 2 + OPPONENT_CREST_H / 2, w: crestW, h: OPPONENT_CREST_H },
      player: { x: crestX, y: height - EDGE - CREST_H / 2 + 2, w: crestW, h: CREST_H },
    },
  }
}

/** Picks the arrangement that shows the larger fighter cards. */
export function boardLayout(width: number, height: number): BoardLayout {
  const beside = cardHeight(width - 2 * (MIN_TILE_W + COL_GAP), height - 2 * EDGE)
  const stacked = cardHeight(width - 2 * EDGE, height - 2 * STRIP_H - DICE_ROW_H - 2 * EDGE)
  if (beside >= stacked) return besideLayout(width, height, beside)
  return stackedLayout(width, height, stacked)
}
