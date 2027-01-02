/**
 * restThemes — one small world per dialog skin for the rest animation: the colors of its sky and
 * what stands below it. Painters with more to draw live in restFantasy.ts and restCities.ts.
 */
import type { SkinId } from '@/skins/skinRegistry'
import type { DayPhase } from '@/utils/dayPhases'
import type { SkyColors } from './restSky.ts'
import { hex, type Painter } from './restStage.ts'
import * as cities from './restCities.ts'
import * as fantasy from './restFantasy.ts'

export interface RestTheme {
  sky: Record<DayPhase, SkyColors>
  /** Behind the land: stars, sun, moon, clouds. */
  heaven: Painter
  land: Painter
  /** In front of everything: rain, fog. */
  air?: Painter
  /** Size of one drawn dot in CSS pixels; large dots make pixel art. */
  dot?: number
}

const sky = (dawn: string, day: string, dusk: string, night: string): Record<DayPhase, SkyColors> => {
  const pair = (colors: string): SkyColors => colors.split(' ').map(hex) as SkyColors
  return { dawn: pair(dawn), day: pair(day), dusk: pair(dusk), night: pair(night) }
}

export const REST_THEMES: Record<SkinId, RestTheme> = {
  classic: {
    sky: sky('#39508f #f7b27a', '#2f7fd1 #b9e2f5', '#3d2f78 #f58a5b', '#050a1f #1d2b57'),
    heaven: fantasy.openSky,
    land: fantasy.pineCamp,
  },
  chronicle: {
    sky: sky('#a9835f #f2c98b', '#8fb0a6 #f0deb2', '#6b3a3c #e59a55', '#171a2b #3f3a4a'),
    heaven: fantasy.engravedSky,
    land: fantasy.castle,
  },
  grimoire: {
    sky: sky('#2b1216 #8c4a35', '#4a3b38 #a58f78', '#2c0c12 #a3261f', '#080506 #331016'),
    heaven: fantasy.bloodMoonSky,
    land: fantasy.cathedral,
    air: fantasy.bats,
  },
  eldritch: {
    sky: sky('#1b2a1c #7d8a4a', '#40523f #a5ad84', '#1f2413 #7c6a2a', '#030604 #16271a'),
    heaven: fantasy.watchingSky,
    land: fantasy.deadWood,
    air: fantasy.fog,
  },
  ancient: {
    sky: sky('#5b3b4a #f0a45f', '#5f97b0 #f0dcae', '#58233a #ee7a35', '#0a0a1a #2d2136'),
    heaven: fantasy.openSky,
    land: fantasy.standingStones,
  },
  toon: {
    sky: sky('#ff9ecb #ffe27a', '#3bb7ff #c8f3ff', '#8a4fff #ff9a5c', '#1b1f78 #4a48c9'),
    heaven: fantasy.cartoonSky,
    land: fantasy.cartoonHills,
  },
  pixel: {
    sky: sky('#5a4fb0 #ff9f8a', '#3c8cf0 #a8e4ff', '#4a2a8c #ff7a5c', '#0a0d3c #2a2f86'),
    heaven: fantasy.pixelSky,
    land: fantasy.pineCamp,
    dot: 5,
  },
  noir: {
    sky: sky('#2c2c2e #a9a59b', '#77767a #cfcbc0', '#1e1d20 #8c867b', '#060607 #2b2b2f'),
    heaven: cities.smokySky,
    land: cities.hotelStreet,
    air: cities.rain,
  },
  thriller: {
    sky: sky('#1c2a3a #c98a6b', '#5d7890 #c3d0da', '#1a2233 #d6573c', '#04070c #17222f'),
    heaven: cities.smokySky,
    land: cities.towers,
  },
  terminal: {
    sky: sky('#12103a #ff5fa2', '#073b57 #4fd6e8', '#1a0b3d #ff4f7b', '#01060c #062638'),
    heaven: cities.stripedSun,
    land: cities.neonGrid,
  },
  starship: {
    sky: sky('#050816 #16275a', '#081030 #1d3a78', '#050816 #2a1f55', '#02030b #0a1030'),
    heaven: cities.deepSpace,
    land: cities.planet,
  },
  sitcom: {
    sky: sky('#f7a9a0 #ffe3b0', '#6cc5d9 #e9f7ee', '#8a5a9c #ffb27a', '#17305a #3e5f8f'),
    heaven: fantasy.openSky,
    land: cities.suburb,
  },
}
