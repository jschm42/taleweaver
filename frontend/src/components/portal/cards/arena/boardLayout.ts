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
  /** Space for each side's dice: a column right of its portrait (a row on narrow boards). */
  dice: { opponent: CenteredBox; player: CenteredBox }
  /** The row of seal slots on each portrait, above the status (on the picture's foot on narrow boards). */
  seals: { opponent: CenteredBox; player: CenteredBox }
}

/** Upper left corner of each portrait, where the discard piles are shown. */
export function pileCorners(layout: BoardLayout, height: number): Record<'opponent' | 'player', { x: number; y: number }> {
  return { opponent: { x: EDGE, y: EDGE }, player: { x: EDGE, y: height - layout.portrait.h + EDGE } }
}

const CARD_RATIO = 0.67
const EDGE = 8
const COL_GAP = 12
const MAX_COL_GAP = 40
/** Space between the two card rows; holds the path names. */
const ROW_GAP = 22
const MAX_CARD_H = 360
const MIN_CARD_H = 96
const CREST_H = 70
/** Width of the dice columns, height of the dice rows on narrow boards. */
const DICE_COLUMN_W = 56
const DICE_ROW_H = 40
const MIN_TILE_W = 168
const MAX_TILE_W = 280
const MAX_SEAL_H = 64
/** Upper edge of a portrait that stays free for the discard pile. */
const PILE_H = 32
/** Height of the hero strips above and below the cards on narrow boards. */
const STRIP_H = CREST_H + DICE_ROW_H + EDGE

const clamp = (value: number, min: number, max: number): number => Math.max(min, Math.min(max, value))

function cardHeight(freeWidth: number, freeHeight: number): number {
  const byWidth = (freeWidth - 2 * COL_GAP) / 3 / CARD_RATIO
  return Math.round(clamp(Math.min(byWidth, (freeHeight - ROW_GAP) / 2), MIN_CARD_H, MAX_CARD_H))
}

/** Wide board: both hero tiles stand left of the cards, the opponent's above the player's, each with its dice on the right. */
function besideLayout(width: number, height: number, cardH: number): BoardLayout {
  const card = { w: Math.round(cardH * CARD_RATIO), h: cardH }
  const free = width - DICE_COLUMN_W - 3 * card.w - 5 * COL_GAP
  const tileW = Math.round(clamp(free, MIN_TILE_W, MAX_TILE_W))
  const gap = COL_GAP + clamp((free - tileW) / 4, 0, MAX_COL_GAP - COL_GAP)
  const diceX = tileW + COL_GAP / 2 + DICE_COLUMN_W / 2
  const middle = (tileW + COL_GAP + DICE_COLUMN_W + width) / 2
  const portrait = { w: tileW, h: Math.round(Math.min((height - ROW_GAP) / 2, tileW * 1.35)) }
  const crestW = tileW - 2 * EDGE
  const sealW = crestW / 3
  const sealH = Math.round(Math.min(MAX_SEAL_H, sealW, portrait.h - CREST_H - PILE_H - 3 * EDGE))
  const aboveCrest = CREST_H + EDGE + 4 + sealH / 2
  const dice = { x: diceX, w: DICE_COLUMN_W, h: portrait.h - 2 * EDGE }
  return {
    card,
    columns: [-1, 0, 1].map((i) => middle + i * (card.w + gap)),
    rows: { opponent: height / 2 - (cardH + ROW_GAP) / 2, player: height / 2 + (cardH + ROW_GAP) / 2 },
    portrait,
    crest: {
      opponent: { x: tileW / 2, y: portrait.h - EDGE - CREST_H / 2, w: crestW, h: CREST_H },
      player: { x: tileW / 2, y: height - EDGE - CREST_H / 2, w: crestW, h: CREST_H },
    },
    dice: {
      opponent: { ...dice, y: portrait.h / 2 },
      player: { ...dice, y: height - portrait.h / 2 },
    },
    seals: {
      opponent: { x: tileW / 2, y: portrait.h - aboveCrest, w: crestW, h: sealH },
      player: { x: tileW / 2, y: height - aboveCrest, w: crestW, h: sealH },
    },
  }
}

/** Narrow board: portrait, status and dice share a strip above and below the cards. */
function stackedLayout(width: number, height: number, cardH: number): BoardLayout {
  const card = { w: Math.round(cardH * CARD_RATIO), h: cardH }
  const gap = clamp((width - 2 * EDGE - 3 * card.w) / 2, 4, MAX_COL_GAP)
  const portrait = { w: Math.round(clamp(width * 0.28, 84, 120)), h: STRIP_H }
  const middle = height / 2
  const crestW = Math.min(300, width - portrait.w - EDGE)
  const crestX = portrait.w - EDGE + crestW / 2
  // The status covers the right edge of the portrait.
  const seals = { x: (portrait.w - EDGE) / 2, w: portrait.w - 2 * EDGE, h: Math.round((portrait.w - 2 * EDGE) / 3) }
  return {
    card,
    columns: [-1, 0, 1].map((i) => width / 2 + i * (card.w + gap)),
    rows: { opponent: middle - (cardH + ROW_GAP) / 2, player: middle + (cardH + ROW_GAP) / 2 },
    portrait,
    crest: {
      opponent: { x: crestX, y: EDGE / 2 + CREST_H / 2, w: crestW, h: CREST_H },
      player: { x: crestX, y: height - EDGE / 2 - CREST_H / 2, w: crestW, h: CREST_H },
    },
    dice: {
      opponent: { x: crestX, y: EDGE / 2 + CREST_H + DICE_ROW_H / 2, w: crestW, h: DICE_ROW_H },
      player: {
        x: crestX,
        y: height - EDGE / 2 - CREST_H - DICE_ROW_H / 2,
        w: crestW,
        h: DICE_ROW_H,
      },
    },
    seals: {
      opponent: { ...seals, y: STRIP_H - EDGE / 2 - seals.h / 2 },
      player: { ...seals, y: height - EDGE / 2 - seals.h / 2 },
    },
  }
}

/** Picks the arrangement that shows the larger fighter cards. */
export function boardLayout(width: number, height: number): BoardLayout {
  const beside = cardHeight(width - MIN_TILE_W - DICE_COLUMN_W - 3 * COL_GAP, height - 2 * EDGE)
  const stacked = cardHeight(width - 2 * EDGE, height - 2 * STRIP_H)
  if (beside >= stacked) return besideLayout(width, height, beside)
  return stackedLayout(width, height, stacked)
}
