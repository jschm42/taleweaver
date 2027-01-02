/** restStage — what every painter of the rest animation draws with. */
import { css, mix, type Rgb, type SkyState } from './restSky.ts'

export interface Stage {
  ctx: CanvasRenderingContext2D
  w: number
  h: number
  /** One percent of the shorter side: sizes follow the screen, upright and sideways. */
  u: number
  /** Where the land begins. */
  ground: number
  /** Seconds since the animation began (0 stands still). */
  time: number
  sky: SkyState
}

export type Painter = (stage: Stage) => void
/** Height of a ridge above the ground line in `u`, for a position in `u`. */
export type Ridge = (x: number) => number

export const hex = (value: string): Rgb =>
  [1, 3, 5].map((at) => parseInt(value.slice(at, at + 2), 16)) as Rgb

/** The same "random" number from 0 to 1 for the same seed, so nothing jumps between frames. */
export function noise(seed: number): number {
  const value = Math.sin(seed * 127.1 + 11.7) * 43758.5453
  return value - Math.floor(value)
}

/** A color that turns with the daylight. */
export const lit = (stage: Stage, day: string, night: string): Rgb => mix(hex(day), hex(night), stage.sky.night)

export function fill(stage: Stage, color: Rgb | string, alpha = 1): void {
  stage.ctx.fillStyle = typeof color === 'string' ? css(hex(color), alpha) : css(color, alpha)
}

export function disc(stage: Stage, x: number, y: number, radius: number): void {
  stage.ctx.beginPath()
  stage.ctx.arc(x, y, Math.max(0, radius), 0, Math.PI * 2)
  stage.ctx.fill()
}

export function glow(stage: Stage, x: number, y: number, radius: number, color: Rgb | string, alpha: number): void {
  const rgb = typeof color === 'string' ? hex(color) : color
  const light = stage.ctx.createRadialGradient(x, y, 0, x, y, radius)
  light.addColorStop(0, css(rgb, alpha))
  light.addColorStop(1, css(rgb, 0))
  stage.ctx.fillStyle = light
  stage.ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2)
}

/** A closed shape from points in `u`, relative to `x` and the ground line (up is positive). */
export function shape(stage: Stage, x: number, base: number, points: [number, number][]): void {
  const { ctx, u } = stage
  ctx.beginPath()
  points.forEach(([px, py]) => ctx.lineTo(x + px * u, base - py * u))
  ctx.closePath()
  ctx.fill()
}

/** Fills everything below a ridge. */
export function ridge(stage: Stage, height: Ridge, step = 1): void {
  const { ctx, w, h, u, ground } = stage
  ctx.beginPath()
  ctx.moveTo(0, h)
  for (let x = 0; x <= w + step * u; x += step * u) ctx.lineTo(x, ground - height(x / u) * u)
  ctx.lineTo(w + step * u, h)
  ctx.closePath()
  ctx.fill()
}

/** Where a body on its way from the left to the right edge stands. */
export function onArc(stage: Stage, share: number): { x: number; y: number } {
  const top = stage.h * 0.17
  return {
    x: stage.w * (0.06 + 0.88 * share),
    y: stage.ground + stage.u * 6 - (stage.ground + stage.u * 6 - top) * Math.sin(Math.PI * share),
  }
}

export function stars(stage: Stage, count: number, color = '#ffffff', size = 0.28): void {
  const visible = Math.max(0, stage.sky.night - 0.3) / 0.7
  if (!visible) return
  for (let i = 0; i < count; i += 1) {
    const twinkle = 0.65 + 0.35 * Math.sin(stage.time * 1.4 + i * 2.1)
    fill(stage, color, visible * twinkle * (0.35 + 0.65 * noise(i + 300)))
    disc(stage, noise(i) * stage.w, noise(i + 90) * stage.ground, size * stage.u * (0.5 + noise(i + 200)))
  }
}

/** Soft clouds that follow the passing hours. */
export function clouds(stage: Stage, color: Rgb | string, alpha: number, count = 5): void {
  const { w, u, ground, time } = stage
  for (let i = 0; i < count; i += 1) {
    const width = (16 + 12 * noise(i + 40)) * u
    const x = ((noise(i + 50) * (w + width * 2) + time * u * (2 + 2 * noise(i + 60))) % (w + width * 2)) - width
    const y = ground * (0.12 + 0.5 * noise(i + 70))
    fill(stage, color, alpha)
    stage.ctx.beginPath()
    for (const [dx, dy, r] of [[-0.3, 0, 0.13], [-0.1, -0.07, 0.19], [0.13, -0.04, 0.16], [0.32, 0.01, 0.11]]) {
      stage.ctx.moveTo(x + (dx + r) * width, y + dy * width)
      stage.ctx.arc(x + dx * width, y + dy * width, r * width, 0, Math.PI * 2)
    }
    stage.ctx.rect(x - 0.3 * width, y, 0.62 * width, 0.12 * width)
    stage.ctx.fill()
  }
}

/** A row of house fronts; `each` draws what belongs to one house. */
export function houses(
  stage: Stage,
  seed: number,
  size: { width: [number, number]; height: [number, number] },
  each?: (x: number, top: number, width: number, index: number) => void,
): void {
  const { ctx, w, h, u, ground } = stage
  let x = -noise(seed) * size.width[0] * u
  for (let i = 0; x < w; i += 1) {
    const width = (size.width[0] + (size.width[1] - size.width[0]) * noise(seed + i * 3)) * u
    const top = ground - (size.height[0] + (size.height[1] - size.height[0]) * noise(seed + i * 7 + 1)) * u
    const color = ctx.fillStyle
    ctx.fillRect(Math.floor(x), top, Math.ceil(width) + 1, h - top)
    each?.(x, top, width, i)
    ctx.fillStyle = color
    x += width
  }
}

/** Windows of one front; they go on one after another when it gets dark. */
export function windows(stage: Stage, x: number, top: number, width: number, seed: number, color: string): void {
  const { ctx, u, ground } = stage
  const columns = Math.max(1, Math.floor(width / (2.6 * u)))
  const gap = width / columns
  for (let row = 0; top + (row * 3.4 + 4) * u < ground + 4 * u; row += 1) {
    for (let column = 0; column < columns; column += 1) {
      const id = seed * 31 + row * 7 + column
      if (noise(id) < 0.45 || stage.sky.night < 0.25 + noise(id + 5) * 0.6) continue
      fill(stage, color, 0.55 + 0.4 * noise(id + 9))
      ctx.fillRect(x + column * gap + gap * 0.3, top + (row * 3.4 + 2) * u, gap * 0.4, 1.7 * u)
    }
  }
}

export function fire(stage: Stage, x: number, base: number, size: number): void {
  const { ctx, u, time } = stage
  glow(stage, x, base - size * 0.4 * u, size * 5 * u, '#ff9a3c', 0.16 + 0.34 * stage.sky.night)
  fill(stage, '#2a150b')
  ctx.fillRect(x - size * 0.6 * u, base - 0.5 * u, size * 1.2 * u, 0.9 * u)
  for (const [color, scale] of [['#e2541b', 1], ['#ff9f2e', 0.68], ['#ffe08a', 0.36]] as const) {
    const sway = Math.sin(time * 7 + scale * 5) * 0.12 * size * u
    const height = size * scale * u * (1.25 + 0.16 * Math.sin(time * 11 + scale * 9))
    const half = size * scale * 0.42 * u
    fill(stage, color)
    ctx.beginPath()
    ctx.moveTo(x - half, base)
    ctx.quadraticCurveTo(x - half * 1.1, base - height * 0.55, x + sway, base - height)
    ctx.quadraticCurveTo(x + half * 1.1, base - height * 0.5, x + half, base)
    ctx.fill()
  }
  for (let i = 0; i < 14; i += 1) {
    const life = (time * (0.25 + 0.2 * noise(i)) + noise(i + 20)) % 1
    fill(stage, '#ffb35c', (1 - life) * 0.9)
    disc(stage, x + Math.sin(life * 6 + i) * size * 0.5 * u, base - (1 + life * 5) * size * u, 0.22 * u)
  }
}
