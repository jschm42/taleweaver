/**
 * restThemes — the look of the rest animation per dialog skin: the light of each part of the day
 * and a seamless pattern for the background. The pattern is only a mask, so its color is always
 * the accent of the skin.
 */
import type { SkinId } from '@/skins/skinRegistry'
import type { DayPhase } from '@/utils/dayPhases'

export interface RestTheme {
  light: Record<DayPhase, string>
  /** One tile as CSS `mask-image`. */
  pattern: string
  /** Width and height of the tile in CSS pixels; the pattern drifts by one tile. */
  tile: [number, number]
}

const light = (colors: string): Record<DayPhase, string> => {
  const [dawn, day, dusk, night] = colors.split(' ')
  return { dawn, day, dusk, night }
}

/** Shapes are outlines; `f` marks filled ones. */
function tile(width: number, height: number, shapes: string, stroke = 1.5): Pick<RestTheme, 'pattern' | 'tile'> {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}">`
    + `<style>.f{fill:#000;stroke:none}</style>`
    + `<g fill="none" stroke="#000" stroke-width="${stroke}" stroke-linecap="round" stroke-linejoin="round">${shapes}</g></svg>`
  return { pattern: `url("data:image/svg+xml,${encodeURIComponent(svg)}")`, tile: [width, height] }
}

/** The same shapes at several places of the tile. */
const at = (places: [number, number][], shapes: string): string =>
  places.map(([x, y]) => `<g transform="translate(${x} ${y})">${shapes}</g>`).join('')

/** Places of a brick-like layout: the middle and all four corners. */
const staggered = (w: number, h: number): [number, number][] => [[w / 2, h / 2], [0, 0], [w, 0], [0, h], [w, h]]

const PIXEL_MOON = 'M12 0h20v4h-12v4h-4v16h4v4h12v4h-20v-4h-4v-4h-4v-16h4v-4h4z'

export const REST_THEMES: Record<SkinId, RestTheme> = {
  // Compass stars in a diamond lattice.
  classic: {
    light: light('#f7b27a #b9e2f5 #f58a5b #1d2b57'),
    ...tile(96, 96, '<path d="M0 0L96 96M96 0L0 96"/>'
      + at([[48, 0], [48, 96], [0, 48], [96, 48]], '<path class="f" d="M0-16L3-3L16 0L3 3L0 16L-3 3L-16 0L-3-3z"/>')),
  },
  // Gothic tracery: quatrefoils between lozenges.
  chronicle: {
    light: light('#f2c98b #f0deb2 #e59a55 #3f3a4a'),
    ...tile(100, 100, '<path d="M50 0L100 50L50 100L0 50z"/>'
      + at(staggered(100, 100), '<circle cy="-9" r="9"/><circle cy="9" r="9"/><circle cx="-9" r="9"/><circle cx="9" r="9"/><circle class="f" r="3"/>')),
  },
  // Pentagrams and crescent moons.
  grimoire: {
    light: light('#8c4a35 #a58f78 #a3261f #331016'),
    ...tile(130, 130, at([[65, 65]], '<circle r="34"/><circle r="29"/><path d="M0-29L17 23.5L-27.6-9H27.6L-17 23.5z"/>')
      + at([[0, 0], [130, 0], [0, 130], [130, 130]], '<path class="f" d="M7-20A21 21 0 1 0 7 20A17 17 0 1 1 7-20z"/>')
      + at([[65, 0], [65, 130], [0, 65], [130, 65]], '<path d="M0-9V9M-9 0H9"/>')),
  },
  // Eyes that look out of waves.
  eldritch: {
    light: light('#7d8a4a #a5ad84 #7c6a2a #16271a'),
    ...tile(120, 90, '<path d="M0 22Q30-8 60 22T120 22M0 67Q30 97 60 67T120 67"/>'
      + at(staggered(120, 90), '<path d="M-26 0Q0-22 26 0Q0 22-26 0z"/><circle r="9"/><path class="f" d="M0-8Q5 0 0 8Q-5 0 0-8z"/>')),
  },
  // Greek key.
  ancient: {
    light: light('#f0a45f #f0dcae #ee7a35 #2d2136'),
    ...tile(60, 80, '<path d="M0 50H50V10H10V35H30V25M50 50H60M0 62H60M0 0H60"/><path class="f" d="M30 66l5 5l-5 5l-5-5z"/>', 3),
  },
  // Fat stars and sleepy letters.
  toon: {
    light: light('#ffe27a #c8f3ff #ff9a5c #4a48c9'),
    ...tile(130, 130, at([[32, 34], [97, 99]], '<path class="f" d="M0-22L6.500-8L22-6.500L10.500 3.500L14 19L0 11L-14 19L-10.500 3.500L-22-6.500L-6.500-8z"/>')
      + '<path d="M84 22H108L84 48H108M22 88H40L22 108H40"/>', 7),
  },
  // Moons and plus signs made of blocks.
  pixel: {
    light: light('#ff9f8a #a8e4ff #ff7a5c #2a2f86'),
    ...tile(96, 96, `<g shape-rendering="crispEdges"><path class="f" d="${PIXEL_MOON}"/>`
      + '<path class="f" d="M60 52h8v8h8v8h-8v8h-8v-8h-8v-8h8zM72 12h4v4h-4zM16 68h4v4h-4zM84 84h4v4h-4z"/></g>'),
  },
  // Art deco fans.
  noir: {
    light: light('#a9a59b #cfcbc0 #8c867b #2b2b2f'),
    ...tile(88, 88, at([[44, 44], [0, 88], [88, 88], [0, 0], [88, 0]],
      '<path d="M-44 0A44 44 0 0 1 44 0M-33 0A33 33 0 0 1 33 0M-22 0A22 22 0 0 1 22 0M-11 0A11 11 0 0 1 11 0"/>')),
  },
  // Crosshairs on a city grid.
  thriller: {
    light: light('#c98a6b #c3d0da #d6573c #17222f'),
    ...tile(120, 120, '<path d="M0 0H120M0 0V120" stroke-dasharray="4 6"/>'
      + at([[60, 60]], '<circle r="22"/><circle r="10"/><path d="M0-30V-14M0 14V30M-30 0H-14M14 0H30"/><circle class="f" r="2"/>')),
  },
  // Circuit board.
  terminal: {
    light: light('#ff5fa2 #4fd6e8 #ff4f7b #062638'),
    ...tile(120, 120, '<path d="M0 30H35L55 50V85M120 30H90L75 15V0M75 120V100L90 85H105M20 120V80L30 70M20 0V12"/>'
      + at([[55, 90], [110, 85], [34, 66], [20, 17], [90, 55]], '<circle r="5"/>')
      + '<path d="M90 50V30"/>'),
  },
  // Hexagonal hull plates.
  starship: {
    light: light('#16275a #1d3a78 #2a1f55 #0a1030'),
    ...tile(84, 145.5, '<path d="M42 0V24.250L84 48.500V97L42 121.250V145.500M42 24.250L0 48.500V97L42 121.250"/>'
      + at([[42, 72.75], [0, 0], [84, 0], [0, 145.5], [84, 145.5]], '<path d="M0-12L10.400-6V6L0 12L-10.400 6V-6z"/>')),
  },
  // Wallpaper of the seventies: interlocked rings with starbursts.
  sitcom: {
    light: light('#ffe3b0 #e9f7ee #ffb27a #3e5f8f'),
    ...tile(100, 100, at(staggered(100, 100), '<circle r="40"/><circle r="28"/><circle class="f" r="7"/><path d="M0-18V-12M0 12V18M-18 0H-12M12 0H18M-13-13L-9-9M9 9L13 13M13-13L9-9M-9 9L-13 13"/>'), 4),
  },
}
