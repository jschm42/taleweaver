import { applySkinColors, COLORS, setArenaFont } from '@/components/game/combat/arena/palette'

type ColorKey = keyof typeof COLORS

/** Duel token (skins/duelArena.css) -> board color it drives. Damage colors stay fixed. */
const COLOR_TOKENS: Partial<Record<ColorKey, string>> = {
  ink: '--duel-ink',
  panel: '--duel-panel',
  panelLight: '--duel-panel-light',
  gold: '--duel-gold',
  player: '--duel-player',
  enemy: '--duel-enemy',
}

const EDGE_TINT = 0.16
const DEFAULT_RADIUS = 12

/** Shape and side tints of the board's panels and cards, set by `applyArenaStyle`. */
export const duelStyle = {
  radius: DEFAULT_RADIUS,
  playerEdge: 0x0f2523,
  enemyEdge: 0x26121b,
}

export function parseHex(value: string): number | null {
  const match = /^#([0-9a-f]{6})$/i.exec(value.trim())
  return match ? parseInt(match[1], 16) : null
}

/** Blends two 0xrrggbb colors; `share` is the part of `top`. */
export function mixColors(base: number, top: number, share: number): number {
  return [16, 8, 0].reduce((color, shift) => {
    const from = (base >> shift) & 0xff
    const to = (top >> shift) & 0xff
    return color | (Math.round(from + (to - from) * share) << shift)
  }, 0)
}

/**
 * Takes the design from the CSS tokens visible at `el`. Call before the board is created:
 * its cards and texts read the values once. Returns the font to load.
 */
export function applyArenaStyle(el: HTMLElement): string {
  applySkinColors(el)
  const style = getComputedStyle(el)
  for (const [key, token] of Object.entries(COLOR_TOKENS)) {
    const color = parseHex(style.getPropertyValue(token))
    if (color !== null) COLORS[key as ColorKey] = color
  }
  const font = style.getPropertyValue('--duel-font').trim().replace(/['"]/g, '') || 'Acme'
  setArenaFont(font)
  const radius = parseFloat(style.getPropertyValue('--duel-radius'))
  duelStyle.radius = Number.isFinite(radius) ? radius : DEFAULT_RADIUS
  duelStyle.playerEdge = mixColors(COLORS.panel, COLORS.player, EDGE_TINT)
  duelStyle.enemyEdge = mixColors(COLORS.panel, COLORS.enemy, EDGE_TINT)
  return font
}
